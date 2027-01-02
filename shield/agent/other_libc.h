/* Finds dlopen, dlsym, dlclose and free room in a process whose libc is another
 * file than ours: after an update the process keeps the older, deleted one.
 *
 * Nothing is guessed. The addresses come from the file that the process uses,
 * and all of that file that is never written must be the same, byte for byte,
 * in the memory of the process. Every offset in the file is checked. All of
 * this only reads, and the process is not stopped for it. */
#ifndef OTHER_LIBC_H
#define OTHER_LIBC_H
#include <fcntl.h>
#include <link.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define MOST (64u << 20)                  /* a libc has about 2 MB */
#define OLDER_NAME 0x8000                 /* a name kept only for old programs */
#define NOT_KNOWN "its libc file is damaged, or of a kind that we do not know"

/* Offsets in the file first, and then addresses in the process. */
struct libc { uint64_t dlopen, dlsym, dlclose, room; };

struct elf {
  const uint8_t *bytes;
  uint64_t size;
  const ElfW(Phdr) *segments, *code;
  const ElfW(Shdr) *sections;
  int segment_count, section_count;
};

/* `size` bytes at `at`, or NULL when they are not all in the file, or when a
 * number there would not be at a multiple of `align`. */
static const void *part(const struct elf *f, uint64_t at, uint64_t size, unsigned align) {
  return at % align == 0 && at <= f->size && size <= f->size - at ? f->bytes + at : NULL;
}

static int is_constant(const ElfW(Phdr) *p) {
  return p->p_type == PT_LOAD && !(p->p_flags & PF_W);
}

/* Is this part of the file also in the memory that we compare? */
static int is_compared(const struct elf *f, const ElfW(Shdr) *s) {
  for (int i = 0; i < f->segment_count; i++) {
    const ElfW(Phdr) *p = f->segments + i;
    if (is_constant(p) && s->sh_offset >= p->p_offset && s->sh_size <= p->p_filesz &&
        s->sh_offset - p->p_offset <= p->p_filesz - s->sh_size) return 1;
  }
  return 0;
}

/* The tables of the file. There must be one segment of code, and no more. */
static int read_tables(struct elf *f) {
  const ElfW(Ehdr) *e = part(f, 0, sizeof *e, 8);
  if (!e || memcmp(e->e_ident, ELFMAG "\2\1", SELFMAG + 2) || e->e_type != ET_DYN ||
      e->e_machine != EM_X86_64 || e->e_phentsize != sizeof *f->segments ||
      e->e_shentsize != sizeof *f->sections) return 0;
  f->segment_count = e->e_phnum;
  f->section_count = e->e_shnum;
  f->segments = part(f, e->e_phoff, e->e_phnum * sizeof *f->segments, 8);
  f->sections = part(f, e->e_shoff, e->e_shnum * sizeof *f->sections, 8);
  if (!f->segments || !f->sections) return 0;
  for (int i = 0; i < f->segment_count; i++) {
    const ElfW(Phdr) *p = f->segments + i;
    if (p->p_type != PT_LOAD) continue;
    if (p->p_offset > f->size || p->p_filesz > f->size - p->p_offset ||
        p->p_vaddr > MOST || p->p_memsz > MOST) return 0;
    if (!(p->p_flags & PF_X)) continue;
    if (f->code || !is_constant(p) || p->p_filesz != p->p_memsz) return 0;
    f->code = p;
  }
  return f->code != NULL;
}

/* The only section of this type, if all of it can be compared with the memory. */
static const ElfW(Shdr) *section(const struct elf *f, unsigned type) {
  const ElfW(Shdr) *found = NULL;
  for (int i = 0; i < f->section_count; i++) {
    if (f->sections[i].sh_type != type) continue;
    if (found) return NULL;
    found = f->sections + i;
  }
  return found && is_compared(f, found) ? found : NULL;
}

/* Where the function `name` begins, or 0. Exactly one may have this name. */
static uint64_t function(const struct elf *f, const ElfW(Shdr) *symbols, const ElfW(Shdr) *names,
                         const ElfW(Half) *versions, const char *name) {
  const ElfW(Sym) *s = part(f, symbols->sh_offset, symbols->sh_size, 8);
  const char *text = (const char *)f->bytes + names->sh_offset;
  uint64_t found = 0, begin = f->code->p_vaddr, size = f->code->p_memsz;
  for (uint64_t i = 0; s && i < symbols->sh_size / sizeof *s; i++) {
    if (s[i].st_name >= names->sh_size || strcmp(text + s[i].st_name, name) ||
        versions[i] & OLDER_NAME) continue;
    if (found || ELF64_ST_TYPE(s[i].st_info) != STT_FUNC || s[i].st_shndx == SHN_UNDEF ||
        s[i].st_value < begin || s[i].st_value - begin >= size) return 0;
    found = s[i].st_value;
  }
  return found;
}

/* Fills `to` with offsets. Returns NULL, or why not. */
static const char *find_offsets(struct elf *f, uint64_t room, struct libc *to) {
  const ElfW(Shdr) *symbols, *names, *versions;
  const ElfW(Half) *version;
  if (!read_tables(f) || !(symbols = section(f, SHT_DYNSYM)) ||
      !(versions = section(f, SHT_GNU_versym)) || symbols->sh_link >= (unsigned)f->section_count)
    return NOT_KNOWN;
  names = f->sections + symbols->sh_link;
  version = part(f, versions->sh_offset, versions->sh_size, sizeof *version);
  if (!version || names->sh_type != SHT_STRTAB || !names->sh_size || !is_compared(f, names) ||
      f->bytes[names->sh_offset + names->sh_size - 1] ||        /* the last name must end */
      versions->sh_size / sizeof *version < symbols->sh_size / sizeof(ElfW(Sym))) return NOT_KNOWN;
  to->dlopen = function(f, symbols, names, version, "dlopen");
  to->dlsym = function(f, symbols, names, version, "dlsym");
  to->dlclose = function(f, symbols, names, version, "dlclose");
  if (!to->dlopen || !to->dlsym || !to->dlclose)
    return "its libc has no dlopen, dlsym or dlclose: glibc has them since 2.34";
  to->room = f->code->p_vaddr + f->code->p_memsz;
  return -to->room % 4096 >= room ? NULL : "its libc has no room for the routine";
}

/* All that is never written must be in the memory as it is in the file. */
static int is_in_memory(const struct elf *f, int mem, uint64_t base) {
  static uint8_t now[65536];
  for (int i = 0; i < f->segment_count; i++) {
    const ElfW(Phdr) *p = f->segments + i;
    for (uint64_t at = 0, n; is_constant(p) && at < p->p_filesz; at += n) {
      n = p->p_filesz - at < sizeof now ? p->p_filesz - at : sizeof now;
      if (pread(mem, now, n, (off_t)(base + p->p_vaddr + at)) != (ssize_t)n ||
          memcmp(now, f->bytes + p->p_offset + at, n)) return 0;
    }
  }
  return 1;
}

/* The places in the process that has this file loaded at `base`. */
static const char *find_libc(const uint8_t *bytes, uint64_t size, int mem, uint64_t base,
                             uint64_t room, struct libc *to) {
  struct elf f = {.bytes = bytes, .size = size};
  const char *error = find_offsets(&f, room, to);
  if (error) return error;
  if (!is_in_memory(&f, mem, base)) return "its libc in memory is not as in the file";
  to->dlopen += base; to->dlsym += base; to->dlclose += base; to->room += base;
  return NULL;
}

/* A whole file, or NULL. */
static uint8_t *read_whole(const char *path, uint64_t *size) {
  struct stat s;
  uint8_t *bytes = NULL;
  uint64_t got = 0;
  ssize_t n = 1;
  int fd = open(path, O_RDONLY | O_CLOEXEC);
  if (fd < 0) return NULL;
  if (!fstat(fd, &s) && S_ISREG(s.st_mode) && s.st_size > 0 && s.st_size <= MOST)
    bytes = malloc((size_t)s.st_size);
  while (bytes && got < (uint64_t)s.st_size && n > 0)
    if ((n = read(fd, bytes + got, (size_t)s.st_size - got)) > 0) got += (uint64_t)n;
  close(fd);
  if (bytes && got == (uint64_t)s.st_size) { *size = got; return bytes; }
  free(bytes);
  return NULL;
}
#endif
