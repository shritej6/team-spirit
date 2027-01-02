"""Finding dlopen in a libc that is not ours, with planted damage in the file.
Needs root and gcc on Linux x86-64: run scripts/test-shield.sh test_library

The process TARGET says where its functions are. native/other_libc.c asks the
code of the shield the same, with a good or a damaged copy of the libc file. The
numbers in the tests are places in an ELF file, the format of Linux libraries."""
import random
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import linux  # noqa: E402
from nginx import Refused, Server  # noqa: E402

HERE = Path(__file__).resolve().parent
UNKNOWN = "its libc file is damaged, or of a kind that we do not know"
MISSING = "its libc has no dlopen, dlsym or dlclose: glibc has them since 2.34"
OTHER = "its libc in memory is not as in the file"
NO_ROOM = "its libc has no room for the routine"
NAMES = ("dlopen", "dlsym", "dlclose")
# A process that knows for itself where the three functions are.
TARGET = """import ctypes, time
libc = ctypes.CDLL("libc.so.6")
print(*(hex(ctypes.cast(getattr(libc, name), ctypes.c_void_p).value)[2:] for name in
        ("dlopen", "dlsym", "dlclose")), flush=True)
time.sleep(600)"""
# Types of sections (the first three) and of segments in an ELF file.
DYNSYM, STRTAB, VERSYM, LOAD, NOTE = 11, 3, 0x6FFFFFFF, 1, 4


class Elf:
    """Where the parts of a good libc are, to damage them one at a time.

    Each segment and section is (its place in the file, then its fields in their order)."""

    def __init__(self, data):
        self.data = data
        self.segments = [(at, *struct.unpack_from("<IIQQQQQQ", data, at)) for at in
                         self._table(32, 54)]
        self.sections = [(at, *struct.unpack_from("<IIQQQQIIQQ", data, at)) for at in
                         self._table(40, 58)]

    def _table(self, start, each):
        """Where each entry of a table begins. The head of the file says where, how long and how many."""
        first, (size, count) = struct.unpack_from("<Q", self.data, start)[0], struct.unpack_from("<HH", self.data, each)
        return [first + size * number for number in range(count)]

    def section(self, kind):
        return next(one for one in self.sections if one[2] == kind)

    def code(self):
        return next(one for one in self.segments if one[1] == LOAD and one[2] & 1)

    def symbols(self, name):
        """(place of the symbol, place of its version) for each that has this name."""
        table, versions = self.section(DYNSYM), self.section(VERSYM)
        text = self.sections[table[7]][5]
        for number in range(table[6] // 24):
            at = table[5] + 24 * number
            begin = text + struct.unpack_from("<I", self.data, at)[0]
            if self.data[begin:self.data.index(b"\0", begin)] == name.encode():
                yield at, versions[5] + 2 * number

    def symbol(self, name):
        """The place of the one that new programs get. Bit 0x80 marks a name for old programs only."""
        return next(at for at, version in self.symbols(name) if not self.data[version + 1] & 0x80)


@linux.only
class OtherLibc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.tool = Path(folder.name) / "other_libc"
        subprocess.run(["gcc", "-g", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
                        "-fno-sanitize-recover=all", "-o", cls.tool, HERE / "native/other_libc.c"], check=True)
        cls.target = subprocess.Popen([sys.executable, "-c", TARGET], stdout=subprocess.PIPE, text=True)
        cls.addClassCleanup(cls.target.stdout.close)
        cls.addClassCleanup(cls.target.wait)
        cls.addClassCleanup(cls.target.kill)
        cls.right = cls.target.stdout.readline().split()
        row = re.search(r"^(\w+)-(\w+) .*/libc\.so\.6$", Path(f"/proc/{cls.target.pid}/maps").read_text(), re.M)
        cls.base, cls.file = row[1], Path(f"/proc/{cls.target.pid}/map_files/{row[1]}-{row[2]}")
        cls.elf = Elf(cls.file.read_bytes())

    def ask(self, *copies):
        """What is said of each copy: [(size or None, {place: new bytes})]."""
        lines = [" ".join([str(len(self.elf.data) if size is None else size),
                           *(f"{at} {new.hex()}" for at, new in changes.items())]) for size, changes in copies]
        done = subprocess.run([self.tool, self.file, str(self.target.pid), self.base],
                              input="\n".join(lines) + "\n", capture_output=True, text=True, check=False)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return done.stdout.splitlines()

    def says(self, words, **changes):
        """One copy with changes: names do not matter, {place: bytes} are given."""
        for name, change in changes.items():
            with self.subTest(name):
                self.assertEqual(self.ask((None, change)), [words])

    def test_finds_what_the_process_itself_knows(self):
        (found,) = self.ask((None, {}))
        self.assertEqual(found.split()[:3], self.right)
        code = self.elf.code()
        self.assertEqual(int(found.split()[3], 16), int(self.base, 16) + code[4] + code[7])

    def test_a_file_that_is_cut_off(self):
        whole = len(self.elf.data)
        sizes = [0, 1, 63, 64, 65, 4096, whole // 2, whole - 64, whole - 1]
        self.assertEqual(self.ask(*((size, {}) for size in sizes)), [UNKNOWN] * len(sizes))

    def test_a_file_of_another_kind(self):
        self.says(UNKNOWN, no_elf={0: b"\x7fELG"}, bits_32={4: b"\1"}, other_order={5: b"\2"},
                  program={16: b"\2\0"}, arm={18: b"\xb7\0"}, segment_size={54: b"\x20\0"},
                  section_size={58: b"\x28\0"}, no_segments={56: b"\0\0"}, no_sections={60: b"\0\0"})

    def test_a_missing_symbol(self):
        for name in NAMES:
            at = self.elf.symbol(name)
            far = struct.pack("<Q", self.elf.code()[4] + self.elf.code()[7])
            self.says(MISSING, other_name={at: b"\1\0\0\0"}, name_outside={at: b"\xff" * 4},
                      not_defined={at + 6: b"\0\0"}, chosen_at_start={at + 4: b"\x1a"},
                      a_variable={at + 4: b"\x11"}, before_the_code={at + 8: b"\x10" + bytes(7)},
                      after_the_code={at + 8: far}, far_outside={at + 8: b"\xff" * 8})

    def test_a_libc_from_before_2_34(self):
        """It has the names only for old programs, or not at all."""
        old = {version + 1: b"\x80" for _, version in self.elf.symbols("dlopen")}
        self.says(MISSING, only_old=old)

    def test_two_of_one_name(self):
        both = {version + 1: b"\0" for _, version in self.elf.symbols("dlopen")}
        self.assertEqual(len(both), 2)
        self.says(MISSING, twice=both)

    def test_tables_outside_of_the_file(self):
        names = self.elf.sections[self.elf.section(DYNSYM)[7]]
        far = b"\xf8" + b"\xff" * 7
        changes = {"segments": {32: far}, "sections": {40: far}, "no_such_link": {self.elf.section(DYNSYM)[0] + 40: b"\xff" * 4}}
        for what, one in (("symbols", self.elf.section(DYNSYM)), ("names", names), ("versions", self.elf.section(VERSYM))):
            changes |= {f"{what}_far": {one[0] + 24: far}, f"{what}_long": {one[0] + 32: far},
                        f"{what}_of_no_type": {one[0] + 4: bytes(4)}}
        changes["few_versions"] = {self.elf.section(VERSYM)[0] + 32: struct.pack("<Q", 16)}
        changes["endless_name"] = {names[5] + names[6] - 1: b"x"}
        self.says(UNKNOWN, **changes)

    def test_segments_outside_of_the_file(self):
        at = self.elf.code()[0]
        far, other = b"\xff" * 8, next(one[0] for one in self.elf.segments if one[1] == LOAD and not one[2] & 1)
        self.says(UNKNOWN, file_offset={at + 8: far}, address={at + 16: far}, file_size={at + 32: far},
                  memory_size={at + 40: far}, no_code={at + 4: b"\4"}, code_can_change={at + 4: b"\7"},
                  two_codes={other + 4: b"\5"})

    def test_another_build_of_the_same_libc(self):
        """The build id, a function that moved, and code: the memory is not so."""
        build = next(one[3] for one in self.elf.segments if one[1] == NOTE and
                     b"GNU\0" in self.elf.data[one[3]:one[3] + 16] and self.elf.data[one[3] + 8] == 3)
        moved = {self.elf.symbol("dlopen") + 8: self.elf.data[self.elf.symbol("dlsym") + 8:][:8]}
        code = self.elf.code()
        last = code[3] + code[6] - 1
        self.says(OTHER, build_id={build + 20: bytes([self.elf.data[build + 20] ^ 1])}, moved=moved,
                  last_byte_of_code={last: bytes([self.elf.data[last] ^ 1])})

    def test_no_room(self):
        code = self.elf.code()
        # other_libc.c asks for 300 free bytes at the end of the last page. This leaves 299.
        full = struct.pack("<Q", (code[6] + 4095 & ~4095) - 299)
        self.says(NO_ROOM, full={code[0] + 32: full, code[0] + 40: full})

    def test_chance_never_gives_a_wrong_address(self):
        """3,000 copies with chance damage where it matters. The tool also stops
        at each read outside of the file."""
        chance, elf = random.Random(1), self.elf
        places = [range(64), *(range(one[0], one[0] + 56) for one in elf.segments),
                  *(range(one[0], one[0] + 64) for one in elf.sections),
                  *(range(at, at + 24) for name in NAMES for at, _ in elf.symbols(name))]
        copies = [(None, {chance.choice(chance.choice(places)): chance.randbytes(chance.choice((1, 2, 8)))
                          for _ in range(chance.choice((1, 2, 4)))}) for _ in range(3000)]
        said = self.ask(*copies)
        self.assertEqual(len(said), len(copies))
        right = self.ask((None, {}))[0]
        found = {words for words in said if words not in (UNKNOWN, MISSING, OTHER, NO_ROOM)}
        self.assertLessEqual(found, {right})
        self.assertGreater(sum(words == OTHER for words in said), 100)


class OpenSSL(unittest.TestCase):
    """`status` reads the file that is mapped once its name can be another's."""
    NAME = "/usr/lib/x86_64-linux-gnu/"

    def says(self, name, **files):
        """`mapped` is the file that nginx uses, `named` the one on the disk."""
        server = Server.__new__(Server)
        server.master = 7
        maps = f"7f00-7f01 r--p 00000000 08:00 5      {self.NAME}{name}\n"

        def read(path):
            kind = {"/proc/7/map_files/7f00-7f01": "mapped", f"/proc/7/root{self.NAME}{name}": "named"}[str(path)]
            if kind not in files:
                raise PermissionError(1, "Operation not permitted")
            return files[kind]
        with unittest.mock.patch.object(Path, "read_text", lambda _: maps), \
                unittest.mock.patch.object(Path, "read_bytes", read):
            try:
                return server.openssl()
            except Refused as error:
                return str(error)

    def test_each_case(self):
        old, new = b"..OpenSSL 3.0.13 30 Jan 2024..", b"..OpenSSL 3.5.0 1 Apr 2025.."
        none, updated = "nginx does not use a shared OpenSSL 3", "libcrypto.so.3 (deleted)"
        self.assertEqual(self.says("libcrypto.so.3", named=old), "3.0.13")      # without more rights
        self.assertEqual(self.says(updated, mapped=old, named=new), "3.0.13")
        self.assertIn("cannot be read: Operation not permitted", self.says(updated, named=new))
        self.assertEqual(self.says(updated, mapped=b"no version"), none)
        for name in ("libcrypto.so.1.1", "libcrypto.so.3 (other)", "libcrypto.so.3.bak (deleted)"):
            self.assertEqual(self.says(name, mapped=old, named=old), none)


if __name__ == "__main__":
    unittest.main()
