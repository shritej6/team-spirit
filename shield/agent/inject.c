/* Loads the shield agent into a running process, x86-64 Linux.
 * usage: inject PID|check AGENT.so CONTROL_FILE PROVIDER.so
 *
 * "check" loads everything into this program instead. A damaged file can crash
 * the loader, so it must crash here and not in the server.
 *
 * The process is only borrowed while its main thread waits for events: there
 * it holds no lock and is inside no library, so calling dlopen is safe. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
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

#define LIMIT_US 5000000
#define NO_IMPORTS 6                      /* E_HOOK in agent.c */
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

/* Calls fn(a, b) in the stopped process. It returns to address 0, which
 * faults, and that fault is how we know the call is over. */
static int call(pid_t pid, const struct user_regs_struct *saved, uint64_t fn,
                uint64_t a, uint64_t b, uint64_t *result) {
  struct user_regs_struct r = *saved;
  uint64_t zero = 0;
  int status;
  r.rsp = ((saved->rsp - 128 - 16384) & ~15ULL) - 8;
  r.rip = fn; r.rdi = a; r.rsi = b; r.rax = 0; r.orig_rax = -1;
  if (ptrace(PTRACE_POKEDATA, pid, r.rsp, zero)) return 0;
  ptrace(PTRACE_SETREGS, pid, 0, &r);
  ptrace(PTRACE_CONT, pid, 0, 0);
  long long until = now_us() + LIMIT_US;
  while ((status = next_stop(pid, until)) > 0) {
    if (status >> 16 != PTRACE_EVENT_STOP) break;
    ptrace(PTRACE_CONT, pid, 0, 0);
  }
  if (status <= 0) return 0;
  ptrace(PTRACE_GETREGS, pid, 0, &r);
  *result = r.rax;
  return WSTOPSIG(status) == SIGSEGV && r.rip == 0;
}

/* Start and file identity of libc in a process. */
static uint64_t libc_base(pid_t pid, char *file, size_t n) {
  char path[64], line[512], dev[16], name[256];
  unsigned long start, inode;
  uint64_t base = 0;
  snprintf(path, sizeof path, "/proc/%d/maps", pid);
  FILE *f = fopen(path, "r");
  while (f && !base && fgets(line, sizeof line, f)) {
    if (sscanf(line, "%lx-%*x %*s %*x %15s %lu %255s", &start, dev, &inode, name) != 4) continue;
    if (!strstr(name, "/libc.so.6")) continue;
    snprintf(file, n, "%s %lu", dev, inode);
    base = start;
  }
  if (f) fclose(f);
  return base;
}

/* Copies the strings below the stack in use. Returns where each one landed. */
static int put_strings(pid_t pid, uint64_t sp, char **s, uint64_t *at, int n) {
  uint64_t to = (sp - 128 - 8192) & ~15ULL;
  char path[64];
  int fd, ok = 1;
  snprintf(path, sizeof path, "/proc/%d/mem", pid);
  if ((fd = open(path, O_RDWR | O_CLOEXEC)) < 0) return 0;
  for (int i = 0; ok && i < n; i++) {
    size_t len = strlen(s[i]) + 1;
    ok = len <= 1024 && pwrite(fd, s[i], len, (off_t)to) == (ssize_t)len;
    at[i] = to;
    to += (len + 15) & ~15ULL;
  }
  close(fd);
  return ok;
}

/* Loads and starts the agent. Unloads it again when it refuses. */
static const char *load(pid_t pid, const struct user_regs_struct *regs,
                        uint64_t shift, char **paths) {
  char *strings[] = {paths[0], paths[1], paths[2], "shield_start"};
  uint64_t at[4], handle, start, code;
  if (!put_strings(pid, regs->rsp, strings, at, 4)) return "could not write strings";
  if (!call(pid, regs, (uint64_t)dlopen + shift, at[0], RTLD_NOW, &handle)) return "dlopen crashed";
  if (!handle) return "the agent did not load";
  if (!call(pid, regs, (uint64_t)dlsym + shift, handle, at[3], &start) || !start)
    return "the agent has no shield_start";
  if (!call(pid, regs, start, at[1], at[2], &code)) return "the agent crashed";
  code = (uint32_t)code;
  if (!code) return NULL;
  call(pid, regs, (uint64_t)dlclose + shift, handle, 0, &start);
  return code < sizeof why / sizeof *why ? why[code] : "unknown agent error";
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
  char mine[64] = "", theirs[64] = "";
  sigset_t all;
  uint64_t old_mask, mask = ~0ULL;
  if (argc != 5) { fprintf(stderr, "usage: inject PID AGENT CONTROL PROVIDER\n"); return 2; }
  if (!strcmp(argv[1], "check")) return check(argv + 2);
  pid_t pid = atoi(argv[1]);
  uint64_t base = libc_base(pid, theirs, sizeof theirs);
  uint64_t own = libc_base(getpid(), mine, sizeof mine);
  if (!base || !own || strcmp(mine, theirs)) { fprintf(stderr, "refused: libc differs\n"); return 1; }
  sigfillset(&all);
  sigprocmask(SIG_BLOCK, &all, NULL);     /* never leave a process half-way */
  if (!stop_safely(pid, &regs)) { fprintf(stderr, "refused: no safe moment to stop\n"); return 1; }
  long long begin = now_us();
  for (int s = 0; s < 6; s++)             /* faults must still reach us */
    mask &= ~(1ULL << ((int[]){SIGSEGV, SIGBUS, SIGILL, SIGFPE, SIGTRAP, SIGABRT}[s] - 1));
  ptrace(PTRACE_GETSIGMASK, pid, 8, &old_mask);
  ptrace(PTRACE_SETSIGMASK, pid, 8, &mask);
  const char *error = load(pid, &regs, base - own, argv + 2);
  ptrace(PTRACE_SETREGS, pid, 0, &regs);
  ptrace(PTRACE_SETSIGMASK, pid, 8, &old_mask);
  ptrace(PTRACE_DETACH, pid, 0, 0);
  if (error) { fprintf(stderr, "refused: %s\n", error); return 1; }
  printf("paused_us %lld\n", now_us() - begin);
  return 0;
}
