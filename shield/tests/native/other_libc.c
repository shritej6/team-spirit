/* Asks agent/other_libc.h about damaged copies of a libc, for test_library.py.
 * usage: other_libc FILE PID BASE   (BASE: where PID has its libc, in hex)
 * Each line that comes in is one copy: its SIZE, then OFFSET HEX for each place
 * to change. Each line that goes out: the addresses of dlopen, dlsym, dlclose
 * and the free room, or why not. */
#include "../../agent/other_libc.h"
#include <stdio.h>

/* Writes the new bytes into the copy. What is outside of it is left out. */
static void change(uint8_t *bytes, uint64_t size, char *words) {
  char *at, *hex, *rest = NULL;
  for (at = strtok_r(words, " \n", &rest); at; at = strtok_r(NULL, " \n", &rest)) {
    uint64_t to = strtoull(at, NULL, 10);
    unsigned byte;
    for (hex = strtok_r(NULL, " \n", &rest); *hex && sscanf(hex, "%2x", &byte) == 1; hex += 2, to++)
      if (to < size) bytes[to] = (uint8_t)byte;
  }
}

int main(int argc, char **argv) {
  static char line[65536];
  char path[64], *words;
  uint64_t whole;
  if (argc != 4) return 2;
  uint8_t *good = read_whole(argv[1], &whole);
  snprintf(path, sizeof path, "/proc/%s/mem", argv[2]);
  int mem = open(path, O_RDONLY);
  if (!good || mem < 0) { perror("other_libc"); return 2; }
  while (fgets(line, sizeof line, stdin)) {
    struct libc found = {0};
    uint64_t size = strtoull(line, &words, 10);
    uint8_t *copy = malloc(size + !size);        /* no longer: reading past it is seen */
    memcpy(copy, good, size < whole ? size : whole);
    change(copy, size, words);
    /* 300: how many free bytes we ask for, in place of the size of the routine. */
    const char *error = find_libc(copy, size, mem, strtoull(argv[3], NULL, 16), 300, &found);
    if (error) printf("%s\n", error);
    else printf("%lx %lx %lx %lx\n", found.dlopen, found.dlsym, found.dlclose, found.room);
    free(copy);
  }
  free(good);
  return 0;
}
