/* Shield agent: runs inside a live nginx and gives new connections a
 * quantum-safe key exchange. shield/README.md explains the design.
 *
 * OpenSSL 3.0 fills a context's table of key-exchange groups once, when the
 * context is created. The agent loads the provider, creates a fresh context
 * whose table does know the new groups, and exchanges the two tables. This
 * happens on nginx's own event-loop thread, between two OpenSSL calls. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <elf.h>
#include <fcntl.h>
#include <link.h>
#include <malloc.h>
#include <stdint.h>
#include <string.h>
#include <strings.h>
#include <sys/mman.h>
#include <unistd.h>
#include <openssl/crypto.h>
#include <openssl/err.h>
#include <openssl/provider.h>
#include <openssl/ssl.h>

#ifndef SHIELD_OPENSSL            /* the tests build agents with wrong values */
#define SHIELD_OPENSSL "3.0."
#endif
#ifndef SHIELD_X25519
#define SHIELD_X25519 0x001d
#endif
#define X25519MLKEM768 0x11ec
#define MAX_GROUPS 256
#define PAGE_MAGIC 0x444c4853u

/* Written by the controller, read-only here, shared by all nginx processes. */
struct control { uint32_t magic, mode; char groups[248]; };

/* TLS_GROUP_INFO in ssl/ssl_local.h of OpenSSL 3.0. Checked before use. */
struct group {
  char *tlsname, *realname, *algorithm;
  unsigned int secbits;
  uint16_t id;
  int mintls, maxtls, mindtls, maxdtls;
  char is_kem;
};
struct table { struct group *list; size_t len, max; };

enum { OK, E_VERSION, E_CONTROL, E_PROVIDER, E_LAYOUT, E_GROUPS, E_HOOK };

static const struct control *control;
static size_t table_at;                   /* offset of the table in SSL_CTX */

/* Copies memory that may not be mapped. A bad address is an error, not a crash. */
static int peek(void *to, const void *from, size_t n) {
  int fd[2], ok;
  if (pipe2(fd, O_CLOEXEC)) return 0;
  ok = write(fd[1], from, n) == (ssize_t)n && read(fd[0], to, n) == (ssize_t)n;
  close(fd[0]);
  close(fd[1]);
  return ok;
}

/* True when *t really is a group table: every entry readable, X25519 named. */
static int is_table(const struct table *t, int need_new) {
  struct group g;
  char name[16];
  int x25519 = 0, fresh = 0;
  if (t->len < 1 || t->len > t->max || t->max > MAX_GROUPS) return 0;
  if (!t->list || (uintptr_t)t->list % sizeof(void *)) return 0;
  for (size_t i = 0; i < t->len; i++) {
    if (!peek(&g, t->list + i, sizeof g) || !g.id) return 0;
    if (!peek(name, g.tlsname, 7)) return 0;
    name[7] = 0;
    x25519 |= g.id == SHIELD_X25519 && !strcasecmp(name, "x25519");
    fresh |= g.id == X25519MLKEM768;
  }
  return x25519 && (fresh || !need_new);
}

static struct table *table_of(SSL_CTX *ctx) {
  return (struct table *)((char *)ctx + table_at);
}

/* Finds the table in a fresh context. Exactly one place may match. */
static int find_table(SSL_CTX *fresh) {
  size_t size = malloc_usable_size(fresh), found = 0;
  for (size_t at = 0; at + sizeof(struct table) <= size; at += sizeof(void *)) {
    if (!is_table((struct table *)((char *)fresh + at), 1)) continue;
    table_at = at;
    found++;
  }
  return found == 1;
}

/* Makes ctx know the new groups. Each context keeps owning exactly one table,
 * so freeing either context later is safe. The donor is never freed. */
static int upgrade_table(SSL_CTX *ctx) {
  struct table *old = table_of(ctx), *new, swap;
  SSL_CTX *donor;
  for (size_t i = 0; i < old->len; i++)
    if (old->list[i].id == X25519MLKEM768) return 1;
  if (!is_table(old, 0) || !(donor = SSL_CTX_new(TLS_method()))) return 0;
  new = table_of(donor);
  if (!is_table(new, 1)) { SSL_CTX_free(donor); return 0; }
  swap = *old;
  *old = *new;
  *new = swap;
  return 1;
}

/* nginx calls this once for each connection it accepts, and never for the
 * connections it opens itself. A failure leaves the connection as it was. */
static void on_accept_state(SSL *ssl) {
  if (__atomic_load_n(&control->mode, __ATOMIC_ACQUIRE)) {
    ERR_set_mark();
    if (upgrade_table(SSL_get_SSL_CTX(ssl)))
      SSL_set1_groups_list(ssl, control->groups);
    ERR_pop_to_mark();
  }
  SSL_set_accept_state(ssl);
}

/* The server name can move a connection to another context in mid-handshake. */
static SSL_CTX *on_set_ctx(SSL *ssl, SSL_CTX *ctx) {
  if (ctx) {
    ERR_set_mark();
    upgrade_table(ctx);
    ERR_pop_to_mark();
  }
  return SSL_set_SSL_CTX(ssl, ctx);
}

struct image {
  const ElfW(Sym) *sym;
  const char *str;
  ElfW(Addr) base, sealed, sealed_end;    /* sealed: read-only after start */
  const ElfW(Rela) *rel[2];
  size_t bytes[2];
};

static int set_slot(const struct image *m, void **slot, void *to) {
  size_t page = sysconf(_SC_PAGESIZE);
  void *start = (void *)((uintptr_t)slot & ~(page - 1));
  int sealed = (uintptr_t)slot >= m->sealed && (uintptr_t)slot < m->sealed_end;
  if (sealed && mprotect(start, page, PROT_READ | PROT_WRITE)) return 0;
  __atomic_store_n(slot, to, __ATOMIC_RELEASE);
  if (sealed) mprotect(start, page, PROT_READ);
  return 1;
}

/* Counts nginx's imports of `name`. When `to` is given, points them at it. */
static int hook(const struct image *m, const char *name, void *to) {
  int n = 0;
  for (int t = 0; t < 2; t++)
    for (size_t i = 0; m->rel[t] && i < m->bytes[t] / sizeof(ElfW(Rela)); i++) {
      const ElfW(Rela) *r = m->rel[t] + i;
      uint32_t s = ELF64_R_SYM(r->r_info);
      if (!s || strcmp(m->str + m->sym[s].st_name, name)) continue;
      n += to ? set_slot(m, (void **)(m->base + r->r_offset), to) : 1;
    }
  return n;
}

static void read_dynamic(struct image *m, const ElfW(Dyn) *d) {
  for (; d->d_tag != DT_NULL; d++) {
    if (d->d_tag == DT_SYMTAB) m->sym = (void *)d->d_un.d_ptr;
    if (d->d_tag == DT_STRTAB) m->str = (void *)d->d_un.d_ptr;
    if (d->d_tag == DT_JMPREL) m->rel[0] = (void *)d->d_un.d_ptr;
    if (d->d_tag == DT_PLTRELSZ) m->bytes[0] = d->d_un.d_val;
    if (d->d_tag == DT_RELA) m->rel[1] = (void *)d->d_un.d_ptr;
    if (d->d_tag == DT_RELASZ) m->bytes[1] = d->d_un.d_val;
  }
}

/* The first entry is the program itself, which is the only one we change. */
static int hook_program(struct dl_phdr_info *info, size_t size, void *done) {
  struct image m = {.base = info->dlpi_addr};
  Dl_info self;
  (void)size;
  for (int i = 0; i < info->dlpi_phnum; i++) {
    const ElfW(Phdr) *p = info->dlpi_phdr + i;
    if (p->p_type == PT_DYNAMIC) read_dynamic(&m, (void *)(m.base + p->p_vaddr));
    if (p->p_type != PT_GNU_RELRO) continue;
    m.sealed = m.base + p->p_vaddr;
    m.sealed_end = m.sealed + p->p_memsz;
  }
  if (!m.sym || !m.str || !hook(&m, "SSL_set_SSL_CTX", NULL) ||
      !hook(&m, "SSL_set_accept_state", NULL)) return 1;
  /* From here on nginx may jump into this library, so it must never unload. */
  if (!dladdr(hook_program, &self) ||
      !dlopen(self.dli_fname, RTLD_NOW | RTLD_NOLOAD | RTLD_NODELETE)) return 1;
  /* Server names first: without that hook they would break the new groups. */
  *(int *)done = hook(&m, "SSL_set_SSL_CTX", on_set_ctx) &&
                 hook(&m, "SSL_set_accept_state", on_accept_state);
  return 1;
}

static int open_control(const char *path) {
  int fd = open(path, O_RDONLY | O_CLOEXEC);
  if (fd < 0) return 0;
  control = mmap(NULL, sizeof *control, PROT_READ, MAP_SHARED, fd, 0);
  close(fd);
  return control != MAP_FAILED && control->magic == PAGE_MAGIC;
}

/* Proves on a private context that the change can work in this process. */
static int rehearse(void) {
  SSL_CTX *fresh = SSL_CTX_new(TLS_method());
  int code = E_PROVIDER;
  if (!fresh) return code;
  code = !find_table(fresh) ? E_LAYOUT
       : !SSL_CTX_set1_groups_list(fresh, control->groups) ? E_GROUPS : OK;
  SSL_CTX_free(fresh);
  return code;
}

/* Called once by the injector. Nothing nginx uses changes before the hooks,
 * and the hooks do nothing until the controller sets the mode. */
__attribute__((visibility("default")))
int shield_start(const char *control_path, const char *provider_path) {
  OSSL_PROVIDER *provider;
  int code = E_PROVIDER, hooked = 0;
  if (strncmp(OpenSSL_version(OPENSSL_VERSION_STRING), SHIELD_OPENSSL,
              strlen(SHIELD_OPENSSL))) return E_VERSION;
  if (!open_control(control_path)) return E_CONTROL;
  ERR_set_mark();
  provider = OSSL_PROVIDER_try_load(NULL, provider_path, 1);
  if (provider) code = rehearse();
  if (code == OK) {
    dl_iterate_phdr(hook_program, &hooked);
    if (!hooked) code = E_HOOK;
  }
  if (code != OK && provider) OSSL_PROVIDER_unload(provider);
  ERR_pop_to_mark();
  return code;
}
