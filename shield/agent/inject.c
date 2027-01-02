/* Loads the shield agent into a running process, x86-64 Linux.
 * usage: inject PID|check AGENT.so CONTROL_FILE PROVIDER.so
 *
 * "check" loads everything into this program instead. A damaged file can crash
 * the loader, so it must crash here and not in the server.
 *
 * The process is only borrowed while its main thread waits for events: there
 * it holds no lock and is inside no library, so calling dlopen is safe.
 *
 * This program can be killed at any moment, and the process must not notice.
 * So it gets a small routine that does the whole job and then returns to where
 * the thread was, without us. Before one PTRACE_SETREGS nothing has changed;
 * after it nobody has to help. We only wait to hear how it went. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <link.h>
#include <signal.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ptrace.h>
#include <sys/syscall.h>
#include <sys/user.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "other_libc.h"

#define LIMIT_US 5000000
/* Signals of a crash, as a string of their numbers. */
#define FAULTS ((const char[]){SIGSEGV, SIGBUS, SIGILL, SIGFPE, SIGTRAP, SIGABRT, 0})
#define NO_IMPORTS 6                      /* E_HOOK in agent.c */
#define NO_START 0xffffffffULL            /* no result yet */
static const char *why[] = {
  "ok", "OpenSSL version is not supported", "control file is not readable",
  "provider did not load", "group table was not recognised",
  "a requested group is unknown", "nginx imports were not found"};

static long long now_us(void) {
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec * 1000000LL + t.tv_nsec / 1000;
}

/* Waits for the next stop. Returns its status, 0 on timeout, -1 if it died. */
static int next_stop(pid_t pid, long long until) {
  int status;
  for (;;) {
    pid_t r = waitpid(pid, &status, WNOHANG | __WALL);
    if (r < 0 || (r > 0 && !WIFSTOPPED(status))) return -1;
    if (r > 0) return status;
    if (now_us() > until) return 0;
    usleep(50);
  }
}

static int waits_for_events(const struct user_regs_struct *r) {
  long n = (long)r->orig_rax, result = (long)r->rax;
  if (result == -ENOSYS) return 0;        /* only entering the call */
  return n == SYS_epoll_wait || n == SYS_epoll_pwait || n == SYS_rt_sigsuspend;
}

/* Runs the process until its main thread is leaving an event wait. */
static int stop_safely(pid_t pid, struct user_regs_struct *regs) {
  long long until = now_us() + LIMIT_US;
  if (ptrace(PTRACE_SEIZE, pid, 0, PTRACE_O_TRACESYSGOOD)) return 0;
  ptrace(PTRACE_INTERRUPT, pid, 0, 0);
  while (now_us() < until) {
    int status = next_stop(pid, now_us() + 5000), sig = WSTOPSIG(status);
    if (status < 0) return 0;
    if (!status) { ptrace(PTRACE_INTERRUPT, pid, 0, 0); continue; }
    ptrace(PTRACE_GETREGS, pid, 0, regs);
    int ours = sig == (SIGTRAP | 0x80) || status >> 16 == PTRACE_EVENT_STOP;
    if (ours && waits_for_events(regs)) return 1;
    ptrace(PTRACE_SYSCALL, pid, 0, ours ? 0 : sig);
  }
  ptrace(PTRACE_INTERRUPT, pid, 0, 0);
  if (next_stop(pid, now_us() + LIMIT_US) > 0) ptrace(PTRACE_DETACH, pid, 0, 0);
  return 0;
}

/* All that the routine needs. It lies below the thread's stack in use. The
 * first 20 values are popped in this order to return to where the thread was. */
struct job {
  uint64_t rax, rcx, rdx, rsi, rdi, rbp, r8, r9, r10, r11, r12, r13, r14, r15, rbx;
  uint64_t rip, cs, eflags, rsp, ss;
  uint64_t dlopen, dlsym, dlclose;        /* 160: addresses in the process */
  uint64_t agent, control, provider, start;            /* 184: its strings */
  uint64_t mask, old_mask;                /* 216: signals during, and before */
  uint64_t handle, code, done;            /* 232: what came of it */
  char text[3 * 1024 + 16];
};
_Static_assert(offsetof(struct job, dlopen) == 160 && offsetof(struct job, agent) == 184 &&
               offsetof(struct job, mask) == 216 && offsetof(struct job, done) == 248,
               "the routine uses these places");

/* The routine. rbx is the job, and the stack is below it. At the end it sends
 * itself SIGURG: that stops it for us if we still watch, and does nothing if
 * we are gone, because ignoring SIGURG is the default. */
__asm__(
  ".pushsection .rodata\n"
  "routine:\n"
  "  mov $14, %eax; mov $2, %edi; lea 216(%rbx), %rsi; lea 224(%rbx), %rdx\n"
  "  mov $8, %r10d; syscall\n"                           /* block signals */
  "  mov 184(%rbx), %rdi; mov $2, %esi; call *160(%rbx)\n"      /* dlopen */
  "  mov %rax, 232(%rbx); test %rax, %rax; jz 2f\n"
  "  mov %rax, %rdi; mov 208(%rbx), %rsi; call *168(%rbx)\n"     /* dlsym */
  "  test %rax, %rax; jz 1f\n"
  "  mov 192(%rbx), %rdi; mov 200(%rbx), %rsi; call *%rax\n"  /* shield_start */
  "  mov %eax, %eax; mov %rax, 240(%rbx); test %eax, %eax; jz 2f\n"
  "1: mov 232(%rbx), %rdi; call *176(%rbx)\n"           /* refused: dlclose */
  "2: movq $1, 248(%rbx)\n"
  "  mov $39, %eax; syscall; mov %eax, %edi\n"
  "  mov $186, %eax; syscall; mov %eax, %esi\n"
  "  mov $23, %edx; mov $234, %eax; syscall\n"                  /* tgkill */
  "  mov $14, %eax; mov $2, %edi; lea 224(%rbx), %rsi; xor %edx, %edx\n"
  "  mov $8, %r10d; syscall\n"                         /* the old signals */
  "  mov %rbx, %rsp\n"
  "  pop %rax; pop %rcx; pop %rdx; pop %rsi; pop %rdi; pop %rbp; pop %r8; pop %r9\n"
  "  pop %r10; pop %r11; pop %r12; pop %r13; pop %r14; pop %r15; pop %rbx\n"
  "  iretq\n"
  "routine_end:\n"
  ".popsection\n");
extern const char routine[], routine_end[];

struct mapping { unsigned long start, end; char file[64]; };

/* Where libc begins in a process, and which file it is. */
static int libc_of(pid_t pid, struct mapping *m) {
  char path[64], line[512], dev[16], name[256];
  unsigned long inode;
  int found = 0;
  snprintf(path, sizeof path, "/proc/%d/maps", pid);
  FILE *f = fopen(path, "r");
  while (f && !found && fgets(line, sizeof line, f)) {
    if (sscanf(line, "%lx-%lx %*s %*x %15s %lu %255s", &m->start, &m->end, dev, &inode, name) != 5)
      continue;
    if (!strstr(name, "/libc.so.6")) continue;
    snprintf(m->file, sizeof m->file, "%s %lu", dev, inode);
    found = 1;
  }
  if (f) fclose(f);
  return found;
}

/* The unused rest of the last page of libc's code, in this program. */
static int find_room(struct dl_phdr_info *info, size_t size, void *room) {
  (void)size;
  if (!strstr(info->dlpi_name, "/libc.so.6")) return 0;
  for (int i = 0; i < info->dlpi_phnum; i++) {
    const ElfW(Phdr) *p = info->dlpi_phdr + i;
    uint64_t end = info->dlpi_addr + p->p_vaddr + p->p_memsz;
    if (p->p_type == PT_LOAD && p->p_flags & PF_X &&
        -end % 4096 >= (uint64_t)(routine_end - routine)) *(uint64_t *)room = end;
  }
  return 1;
}

enum { TAKEN, UNUSED, OURS };

/* What is in the room: each byte must be unused, or ours from before. */
static int look_at_room(int mem, uint64_t at) {
  size_t size = routine_end - routine;
  char now[512];
  if (size > sizeof now || pread(mem, now, size, (off_t)at) != (ssize_t)size) return TAKEN;
  for (size_t i = 0; i < size; i++)
    if (now[i] && now[i] != routine[i]) return TAKEN;
  return memcmp(now, routine, size) ? UNUSED : OURS;
}

static int put_routine(int mem, uint64_t at) {
  ssize_t size = routine_end - routine;
  int is = look_at_room(mem, at);
  return is == OURS || (is == UNUSED && pwrite(mem, routine, size, (off_t)at) == size);
}

/* The process must find our files under the same names. In a container it
 * would find nothing there, or something else. */
static int sees(pid_t pid, const char *path) {
  char theirs[1200];
  struct stat a, b;
  int n = snprintf(theirs, sizeof theirs, "/proc/%d/root%s", pid, path);
  return *path == '/' && n < (int)sizeof theirs && !stat(path, &a) && !stat(theirs, &b) &&
         a.st_dev == b.st_dev && a.st_ino == b.st_ino;
}

/* The process uses another libc file than we do. Its name can belong to a newer
 * file by now, so the kernel gives us the one that is mapped. */
static const char *other_libc(pid_t pid, const struct mapping *m, char **paths, struct libc *to) {
  char path[96];
  uint64_t size;
  const char *error = "its libc file could not be read";
  snprintf(path, sizeof path, "/proc/%d/map_files/%lx-%lx", pid, m->start, m->end);
  uint8_t *bytes = read_whole(path, &size);
  snprintf(path, sizeof path, "/proc/%d/mem", pid);
  int mem = open(path, O_RDONLY | O_CLOEXEC);
  if (bytes && mem >= 0)
    error = find_libc(bytes, size, mem, m->start, routine_end - routine, to);
  if (!error && !look_at_room(mem, to->room)) error = "the room in its libc is in use";
  for (int i = 0; i < 3 && !error; i++)
    if (!sees(pid, paths[i])) error = "it does not see the files of the shield, as in a container";
  if (mem >= 0) close(mem);
  free(bytes);
  return error;
}

/* Where the routine finds what it needs. Nothing is stopped or changed here. */
static const char *locate(pid_t pid, char **paths, struct libc *to) {
  struct mapping theirs, ours;
  uint64_t room = 0;
  if (!libc_of(pid, &theirs) || !libc_of(getpid(), &ours)) return "no libc.so.6 was found: glibc 2.34 or newer is needed";
  if (strcmp(theirs.file, ours.file)) return other_libc(pid, &theirs, paths, to);
  uint64_t shift = theirs.start - ours.start;
  dl_iterate_phdr(find_room, &room);
  if (!room) return "libc has no room for the routine";
  *to = (struct libc){(uint64_t)dlopen + shift, (uint64_t)dlsym + shift,
                      (uint64_t)dlclose + shift, room + shift};
  return NULL;
}

/* Where the thread goes on. A wait that we interrupted ends as if a signal had
 * come, which every wait allows for. */
static void fill_return(struct job *j, const struct user_regs_struct *r) {
  long result = (long)r->rax;
  j->rax = result <= -512 && result >= -516 ? (uint64_t)-EINTR : r->rax;
  j->rcx = r->rcx; j->rdx = r->rdx; j->rsi = r->rsi; j->rdi = r->rdi; j->rbp = r->rbp;
  j->r8 = r->r8; j->r9 = r->r9; j->r10 = r->r10; j->r11 = r->r11; j->r12 = r->r12;
  j->r13 = r->r13; j->r14 = r->r14; j->r15 = r->r15; j->rbx = r->rbx;
  j->rip = r->rip; j->cs = r->cs; j->eflags = r->eflags; j->rsp = r->rsp; j->ss = r->ss;
}

/* Writes the job at address `at`. Its strings follow it. */
static int put_job(pid_t pid, int mem, uint64_t at, const struct libc *libc,
                   char **paths, const struct user_regs_struct *regs) {
  static struct job j;
  const char *strings[] = {paths[0], paths[1], paths[2], "shield_start"};
  uint64_t *to[] = {&j.agent, &j.control, &j.provider, &j.start};
  size_t used = 0;
  fill_return(&j, regs);
  ptrace(PTRACE_GETSIGMASK, pid, 8, &j.old_mask);
  j.dlopen = libc->dlopen; j.dlsym = libc->dlsym; j.dlclose = libc->dlclose;
  j.code = NO_START;
  j.mask = ~(1ULL << (SIGURG - 1));
  for (const char *f = FAULTS; *f; f++) j.mask &= ~(1ULL << (*f - 1));
  for (int i = 0; i < 4; i++) {
    size_t n = strlen(strings[i]) + 1;
    if (n > 1024) return 0;
    memcpy(j.text + used, strings[i], n);
    *to[i] = at + offsetof(struct job, text) + used;
    used += n;
  }
  return pwrite(mem, &j, sizeof j, (off_t)at) == sizeof j;
}

/* Waits until the routine is done. Returns 1, or 0 if it takes too long, or
 * -1 if it crashed. It is stopped then, unless the process is gone. */
static int finish(pid_t pid, int mem, uint64_t at, struct job *j) {
  long long until = now_us() + LIMIT_US;
  int status;
  while ((status = next_stop(pid, until)) > 0) {
    int sig = status >> 16 == PTRACE_EVENT_STOP ? 0 : WSTOPSIG(status);
    if (pread(mem, j, sizeof *j, (off_t)at) != sizeof *j) return -1;
    if (sig == SIGURG && j->done) return 1;
    if (sig && strchr(FAULTS, sig)) return -1;
    ptrace(PTRACE_CONT, pid, 0, sig);
  }
  if (status < 0) return -1;
  ptrace(PTRACE_INTERRUPT, pid, 0, 0);
  next_stop(pid, now_us() + LIMIT_US);
  return 0;
}

/* Loads and starts the agent. It is unloaded again when it refuses. */
static const char *load(pid_t pid, const struct user_regs_struct *regs,
                        const struct libc *libc, char **paths) {
  struct user_regs_struct r = *regs;
  struct job j;
  char path[64];
  uint64_t at = (regs->rsp - 128 - sizeof j) & ~63ULL;
  int mem, ended;
  snprintf(path, sizeof path, "/proc/%d/mem", pid);
  if ((mem = open(path, O_RDWR | O_CLOEXEC)) < 0) return "could not open its memory";
  if (!put_routine(mem, libc->room) || !put_job(pid, mem, at, libc, paths, regs))
    return "could not write its memory";
  r.rip = libc->room; r.rbx = at; r.rsp = at; r.orig_rax = -1; r.eflags = 0x202;
  if (ptrace(PTRACE_SETREGS, pid, 0, &r)) return "could not set its registers";
  ptrace(PTRACE_CONT, pid, 0, 0);
  ended = finish(pid, mem, at, &j);
  if (!ended) return "the agent takes too long";
  if (ended < 0) {                        /* only here does it need our help */
    ptrace(PTRACE_SETREGS, pid, 0, regs);
    ptrace(PTRACE_SETSIGMASK, pid, 8, &j.old_mask);
    return "the agent crashed";
  }
  if (!j.handle) return "the agent did not load";
  if (j.code == NO_START) return "the agent has no shield_start";
  return !j.code ? NULL : j.code < sizeof why / sizeof *why ? why[j.code] : "unknown agent error";
}

/* Everything must work here, up to the point where nginx itself is needed. */
static int check(char **paths) {
  int (*start)(const char *, const char *);
  void *agent = dlopen(paths[0], RTLD_NOW);
  unsigned code;
  if (!agent || !(start = dlsym(agent, "shield_start"))) {
    fprintf(stderr, "refused: the agent did not load: %s\n", dlerror());
    return 1;
  }
  code = start(paths[1], paths[2]);
  if (code == NO_IMPORTS) return 0;
  fprintf(stderr, "refused: %s\n", code && code < NO_IMPORTS ? why[code] : "unexpected agent");
  return 1;
}

int main(int argc, char **argv) {
  struct user_regs_struct regs;
  struct libc libc;
  if (argc != 5) { fprintf(stderr, "usage: inject PID AGENT CONTROL PROVIDER\n"); return 2; }
  if (!strcmp(argv[1], "check")) return check(argv + 2);
  pid_t pid = atoi(argv[1]);
  const char *error = locate(pid, argv + 2, &libc);
  if (error) { fprintf(stderr, "refused: %s\n", error); return 1; }
  if (!stop_safely(pid, &regs)) { fprintf(stderr, "refused: no safe moment to stop\n"); return 1; }
  long long begin = now_us();
  error = load(pid, &regs, &libc, argv + 2);
  ptrace(PTRACE_DETACH, pid, 0, 0);
  if (error) { fprintf(stderr, "refused: %s\n", error); return 1; }
  printf("paused_us %lld\n", now_us() - begin);
  return 0;
}
