"""Numeric template kinds: plain Python functions, never eval.

A kind has a topic, a params spec {name: [allowed values]}, solve(values) for the correct answer,
mistakes(values) for three plausible wrong answers, data sentences and question sentences.
A stem is INTROS[i] (with the scenario) + data[j] + asks[k]; the frame number encodes (i, j, k).
Every parameter value appears in the stem as a number, so the leak tracer can read it back.
"""

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass

from app.core.crypto import canonical_json, sha256
from app.modules.bank.topics import INTROS


@dataclass(frozen=True)
class Kind:
    topic: int
    params: dict[str, list]
    solve: Callable[[dict], float]
    mistakes: Callable[[dict], list[float]]
    data: tuple[str, ...]
    asks: tuple[str, ...]
    unit: str = ""
    power_of_two: bool = False  # options shown as 2^x; solve returns the exponent


KINDS: dict[str, Kind] = {}


def _kind(name: str, **spec) -> None:
    KINDS[name] = Kind(**spec)


def n_frames(kind: str) -> int:
    k = KINDS[kind]
    return len(INTROS) * len(k.data) * len(k.asks)


def combinations(kind: str) -> int:
    return math.prod(len(v) for v in KINDS[kind].params.values())


def all_values(kind: str):
    """Every allowed value set of a kind, as dicts."""
    names = list(KINDS[kind].params)
    for combo in itertools.product(*(KINDS[kind].params[n] for n in names)):
        yield dict(zip(names, combo))


def _fmt(x: float, k: Kind) -> str:
    if k.power_of_two:
        return f"2^{int(x)}"
    text = str(int(x)) if float(x).is_integer() else f"{round(x, 1):.1f}"
    return f"{text} {k.unit}".strip()


def _options(k: Kind, values: dict) -> list[str]:
    """Correct answer first, then three distinct wrong answers (fallback steps only if mistakes collide)."""
    answer = k.solve(values)
    opts = [_fmt(answer, k)]
    for x in k.mistakes(values):
        if _fmt(x, k) not in opts:
            opts.append(_fmt(x, k))
    step = 1
    while len(opts) < 4:  # guard only; tests check that real mistakes are distinct
        for x in (answer + step, answer - step):
            if len(opts) < 4 and _fmt(x, k) not in opts and x > 0:
                opts.append(_fmt(x, k))
        step += 1
    return opts[:4]


def render(kind: str, frame: int, context: str, values: dict) -> tuple[str, list[str], int]:
    """Stem, 4 options and the correct index; the order comes from a hash, so any centre's values render the same way."""
    k = KINDS[kind]
    i, rest = divmod(frame, len(k.data) * len(k.asks))
    j, a = divmod(rest, len(k.asks))
    stem = " ".join([INTROS[i].format(s=context), k.data[j].format(**values), k.asks[a].format(**values)])
    stem = stem[0].upper() + stem[1:]
    opts = _options(k, values)
    key = canonical_json([kind, frame, context, values])
    order = sorted(range(4), key=lambda n: sha256(key + bytes([n])))
    return stem, [opts[n] for n in order], order.index(0)


# --- topic 0: data structures ------------------------------------------------
_kind("array_address", topic=0,
      params={"B": [1000, 2000, 3000, 4000, 5000], "C": [10, 20, 30, 40], "i": [3, 5, 7, 9],
              "j": [2, 4, 6, 8], "w": [2, 4, 8]},
      solve=lambda v: v["B"] + (v["i"] * v["C"] + v["j"]) * v["w"],
      mistakes=lambda v: [v["B"] + v["i"] * v["C"] + v["j"],
                          v["B"] + ((v["i"] - 1) * v["C"] + v["j"] - 1) * v["w"],
                          v["B"] + (v["j"] * v["C"] + v["i"]) * v["w"]],
      data=("A two-dimensional array A has {C} columns and is stored in row-major order from address {B}; each element takes {w} bytes and indices start at zero.",
            "The elements of a zero-indexed, row-major array A with {C} columns take {w} bytes each, and the array begins at byte address {B}.",
            "The base address of a zero-indexed, row-major matrix A is {B}, and every row holds {C} elements of {w} bytes."),
      asks=("What is the address of A[{i}][{j}]?",
            "At which byte address does element A[{i}][{j}] begin?",
            "Compute the byte address of the element in row {i}, column {j}."))

_kind("heap_left_child", topic=0, params={"i": list(range(11, 42))},
      solve=lambda v: 2 * v["i"] + 1,
      mistakes=lambda v: [2 * v["i"], 2 * v["i"] + 2, (v["i"] - 1) // 2],
      data=("A binary min-heap is kept in an array with its root at index 0, and the node at index {i} is being sifted down.",
            "A priority queue stores its binary heap in a zero-based array; the sift-down step has reached index {i}.",
            "In an array-backed binary heap whose root sits at position 0, consider the node at position {i}."),
      asks=("At which index is its left child stored?",
            "Which array index holds the left child of that node?",
            "Find the position of that node's left child."))

_kind("circular_rear", topic=0,
      params={"n": [9, 10, 11, 12], "r": [6, 7, 8], "k": [6, 7, 8, 9]},
      solve=lambda v: (v["r"] + v["k"]) % v["n"],
      mistakes=lambda v: [v["r"] + v["k"], (v["r"] + v["k"] + 1) % v["n"], (v["r"] + v["k"] - 1) % v["n"]],
      data=("A circular queue uses an array of {n} slots numbered from 0, and its rear index {r} holds the most recent item.",
            "A ring buffer has {n} slots, numbered from zero, and its newest item is in slot {r}.",
            "The rear of a circular queue with capacity {n} (indices start at zero) points to index {r}."),
      asks=("If {k} more items are enqueued and none are removed, at which index does the rear end up, assuming there is room?",
            "Assuming enough free slots, where is the newest item stored after {k} further insertions with no removals?",
            "Where does the rear pointer land after {k} enqueue operations, given the queue has room for them?"))

# --- topic 1: algorithms -----------------------------------------------------
_kind("binary_search_comparisons", topic=1, params={"n": list(range(100, 1001, 30))},
      solve=lambda v: v["n"].bit_length(),
      mistakes=lambda v: [v["n"].bit_length() - 1, v["n"].bit_length() + 1, v["n"] // 2],
      data=("A sorted array of {n} distinct keys is searched with binary search.",
            "Binary search runs over a sorted list that holds {n} records.",
            "A table of {n} sorted IDs is searched by repeatedly halving the range."),
      asks=("In the worst case, how many key comparisons does a successful search need?",
            "What is the largest number of comparisons needed to find a key that is present?",
            "How many probes does the worst successful search take?"))

_kind("merge_passes", topic=1, params={"n": list(range(105, 1006, 30))},
      solve=lambda v: (v["n"] - 1).bit_length(),
      mistakes=lambda v: [(v["n"] - 1).bit_length() - 1, (v["n"] - 1).bit_length() + 1, v["n"] // 2],
      data=("Bottom-up merge sort starts from {n} runs of length one and merges pairs of runs in every pass.",
            "An external sorter treats each of {n} records as a sorted run and merges runs two at a time per pass.",
            "Bottom-up merge sort is applied to an array of {n} elements."),
      asks=("How many merge passes are needed until one sorted run remains?",
            "After how many passes is the whole array sorted?",
            "What is the number of passes required?"))

_kind("quicksort_worst", topic=1, params={"n": list(range(20, 51))},
      solve=lambda v: v["n"] * (v["n"] - 1) // 2,
      mistakes=lambda v: [v["n"] * v["n"], v["n"] * (v["n"] + 1) // 2, v["n"] * (v["n"] - 1)],
      data=("Quicksort always takes the first element as its pivot and is given {n} distinct keys that are already sorted.",
            "A naive quicksort that uses the first element as the pivot receives an already sorted array of {n} distinct values.",
            "An array of {n} distinct keys in ascending order is passed to a quicksort whose pivot is always the first element."),
      asks=("How many key comparisons does it make in total?",
            "What is the total number of comparisons performed?",
            "Count the comparisons made by all the partitioning steps."))

# --- topic 2: operating systems ----------------------------------------------
_kind("page_count", topic=2, params={"a": [24, 26, 28, 30, 32], "p": [1, 2, 4, 8, 16, 32, 64]},
      solve=lambda v: 2 ** v["a"] // (v["p"] * 1024),
      mistakes=lambda v: [2 ** v["a"] // v["p"], 2 ** v["a"] // (v["p"] * 512), 2 ** v["a"] // (v["p"] * 2048)],
      data=("A system uses {a}-bit logical addresses and pages of {p} KB.",
            "Virtual addresses are {a} bits wide, and the page size is {p} KB.",
            "Each process sees a {a}-bit virtual address space divided into pages of {p} KB."),
      asks=("How many entries does a single-level page table need?",
            "How many pages does the logical address space contain?",
            "What is the number of virtual pages per process?"),
      unit="pages")

_kind("tlb_access_time", topic=2, params={"h": [80, 90, 95], "t": [15, 25, 35], "m": [100, 120, 140, 160]},
      solve=lambda v: v["t"] + v["m"] + (100 - v["h"]) * v["m"] // 100,
      mistakes=lambda v: [v["t"] + v["m"], v["t"] + 2 * v["m"], v["m"] + (100 - v["h"]) * v["m"] // 100],
      data=("A paged system has a TLB hit ratio of {h}%, a TLB lookup takes {t} ns and one main-memory access takes {m} ns.",
            "TLB lookups cost {t} ns, memory accesses cost {m} ns, and {h}% of translations hit in the TLB.",
            "With a {h}% TLB hit rate, a {t} ns TLB lookup and {m} ns memory, page tables have a single level."),
      asks=("What is the effective memory access time if a miss needs one extra memory access for the page table?",
            "Find the effective access time when a TLB miss costs one additional memory reference.",
            "What is the average time per memory reference if each miss adds one page-table access?"),
      unit="ns")

_kind("disk_access_time", topic=2,
      params={"rpm": [6000, 7500, 10000, 12000, 15000], "s": [3.5, 4.5, 5.5, 6.5, 7.5, 8.5, 9.5]},
      solve=lambda v: v["s"] + 30000 / v["rpm"],
      mistakes=lambda v: [v["s"] + 60000 / v["rpm"], 30000 / v["rpm"], v["s"]],
      data=("A disk spins at {rpm} RPM and has an average seek time of {s} ms.",
            "The drive's platters rotate at {rpm} revolutions per minute, and the average seek takes {s} ms.",
            "Average seek time is {s} ms on a disk that turns at {rpm} RPM."),
      asks=("Ignoring transfer time, what is the average time to reach a random sector?",
            "What is the average access time, counting seek and rotational latency only?",
            "How long, on average, until the head is over a requested sector?"),
      unit="ms")

# --- topic 3: computer networks ----------------------------------------------
_kind("subnet_hosts", topic=3, params={"p": [16, 17, 18, 20, 22, 24], "sub": [2, 4, 8, 16, 32, 64]},
      solve=lambda v: 2 ** (32 - v["p"] - v["sub"].bit_length() + 1) - 2,
      mistakes=lambda v: [2 ** (32 - v["p"] - v["sub"].bit_length() + 1),
                          2 ** (32 - v["p"] - v["sub"].bit_length() + 1) - 1,
                          2 ** (32 - v["p"]) - 2],
      data=("An organisation owns a /{p} address block and splits it into {sub} equal subnets.",
            "A network with prefix length {p} is divided evenly into {sub} subnets.",
            "The address block assigned to a campus has a /{p} prefix, and it is carved into {sub} equal-sized subnets."),
      asks=("How many usable host addresses does each subnet have?",
            "How many hosts can be addressed in each subnet?",
            "What is the number of assignable host addresses per subnet?"),
      unit="hosts")

_kind("link_delay", topic=3,
      params={"L": [500, 1000, 1500], "R": [10, 100], "d": [30, 50, 70, 90, 110, 130]},
      solve=lambda v: 8 * v["L"] // v["R"] + 5 * v["d"],
      mistakes=lambda v: [8 * v["L"] // v["R"], 5 * v["d"], 8 * v["L"] // v["R"] + 10 * v["d"]],
      data=("A {L}-byte frame is sent over a {R} Mbps link that is {d} km long, and signals travel at 200000 km/s.",
            "Over a {d} km cable running at {R} Mbps, a station transmits one {L}-byte packet; propagation speed is 200000 km/s.",
            "Two routers {d} km apart are joined by a {R} Mbps link, and one {L}-byte packet is sent at a propagation speed of 200000 km/s."),
      asks=("How long after transmission starts does the last bit reach the receiver?",
            "What is the sum of the transmission and propagation delays?",
            "Ignoring queuing and processing, what is the one-way delay of the packet?"),
      unit="µs")

_kind("window_size", topic=3, params={"t": [1, 2, 5], "p": list(range(10, 111, 10))},
      solve=lambda v: 1 + 2 * v["p"] // v["t"],
      mistakes=lambda v: [v["p"] // v["t"], 2 * v["p"] // v["t"], 1 + v["p"] // v["t"]],
      data=("On a link, sending one frame takes {t} ms and the one-way propagation delay is {p} ms.",
            "A frame's transmission time is {t} ms, and a signal needs {p} ms to cross the link one way.",
            "A long-haul hop adds {p} ms of one-way propagation, while transmitting a frame takes {t} ms."),
      asks=("What is the smallest sliding-window size that keeps the link fully busy?",
            "How many frames must the sender be allowed to have outstanding to reach full utilisation?",
            "What minimum window avoids any idle time on the link?"),
      unit="frames")

# --- topic 4: DBMS -----------------------------------------------------------
_kind("fk_join_size", topic=4,
      params={"r": [120, 240, 360, 480, 600, 720], "s": [15, 25, 35, 45, 55, 65]},
      solve=lambda v: v["r"],
      mistakes=lambda v: [v["r"] * v["s"], v["s"], v["r"] + v["s"]],
      data=("Table ENROLMENT has {r} rows and table COURSE has {s} rows; ENROLMENT.course_id is a non-null foreign key to COURSE's primary key.",
            "COURSE holds {s} rows, and each of the {r} rows of ENROLMENT references exactly one existing course through a non-null foreign key.",
            "A non-null foreign key in ORDERS, which has {r} rows, references the primary key of CUSTOMER, which has {s} rows."),
      asks=("How many rows does the join of the two tables on that key return?",
            "How many tuples are in the equi-join of the two tables on the foreign key?",
            "What is the size of the join of the two tables on that key?"),
      unit="rows")


def _levels(fanout: int, n: int) -> int:
    levels, reach = 1, fanout
    while reach < n:
        levels, reach = levels + 1, reach * fanout
    return levels


_kind("bplus_levels", topic=4,
      params={"f": [50, 100, 200],
              "N": [30000, 60000, 90000, 150000, 250000, 400000, 600000, 900000, 1500000, 2500000, 4000000]},
      solve=lambda v: _levels(v["f"], v["N"]),
      mistakes=lambda v: [_levels(2, v["N"]), _levels(v["f"], v["N"]) + 1, max(1, _levels(v["f"], v["N"]) - 1)],
      data=("A B+ tree index has nodes with room for {f} pointers each, and it must index {N} records.",
            "Each node of a B+ tree can point to {f} children or records, and the indexed table has {N} rows.",
            "With a fan-out of {f}, a B+ tree is built over {N} keys."),
      asks=("What is the minimum number of levels the tree needs?",
            "At least how many levels must the index have?",
            "How many levels does the shortest possible such tree have?"),
      unit="levels")

_kind("file_blocks", topic=4,
      params={"B": [1024, 2048, 4096], "R": [100, 150, 200, 250], "r": [10000, 20000, 30000]},
      solve=lambda v: -(-v["r"] // (v["B"] // v["R"])),
      mistakes=lambda v: [-(-v["r"] * v["R"] // v["B"]), 2 * -(-v["r"] // (v["B"] // v["R"])),
                          -(-v["r"] // (v["B"] // v["R"] + 1))],
      data=("A file stores {r} fixed-length records of {R} bytes each in disk blocks of {B} bytes, and records may not span blocks.",
            "Blocks are {B} bytes, every record is {R} bytes, and the table has {r} records stored unspanned.",
            "An unspanned heap file holds {r} records of {R} bytes on {B}-byte blocks."),
      asks=("How many blocks does the file occupy?",
            "What is the number of blocks needed to store all the records?",
            "How many disk blocks are required?"),
      unit="blocks")

# --- topic 5: computer organization ------------------------------------------
_kind("amat", topic=5, params={"h": [1, 2], "mr": [2, 4, 5, 8, 10], "pen": [50, 100, 120, 150, 200]},
      solve=lambda v: round(v["h"] + v["mr"] * v["pen"] / 100, 1),
      mistakes=lambda v: [v["h"] + v["pen"], round(v["mr"] * v["pen"] / 100, 1),
                          round(v["h"] + 2 * v["mr"] * v["pen"] / 100, 1)],
      data=("A cache has a hit time of {h} cycles, a miss rate of {mr}% and a miss penalty of {pen} cycles.",
            "Cache hits take {h} cycles, {mr}% of accesses miss, and each miss costs {pen} extra cycles.",
            "The first-level cache answers a hit in {h} cycles, misses {mr}% of the time and pays {pen} cycles per miss."),
      asks=("What is the average memory access time?",
            "Compute the AMAT.",
            "What is the average time per memory access?"),
      unit="cycles")

_kind("pipeline_cycles", topic=5, params={"k": [4, 5, 6, 7, 8], "n": [50, 60, 70, 80, 90, 100, 110]},
      solve=lambda v: v["k"] + v["n"] - 1,
      mistakes=lambda v: [v["n"] * v["k"], v["n"] + v["k"], v["n"]],
      data=("A {k}-stage pipeline runs {n} instructions with no stalls or hazards.",
            "A stream of {n} independent instructions flows through an ideal pipeline of {k} stages.",
            "An ideal processor pipeline has {k} stages of one cycle each and executes {n} instructions."),
      asks=("How many clock cycles does it take to finish all of them?",
            "After how many cycles does the last instruction complete?",
            "What is the total number of cycles needed?"),
      unit="cycles")

_kind("ieee_exponent", topic=5, params={"e": list(range(5, 36))},
      solve=lambda v: v["e"] + 127,
      mistakes=lambda v: [v["e"] + 128, 127 - v["e"], v["e"] + 1023],
      data=("A value equal to 1.5 times 2 to the power {e} is stored in IEEE 754 single precision.",
            "The number 1.25 x 2^{e} is encoded as a single-precision IEEE 754 float.",
            "A normalised single-precision IEEE 754 number has the true exponent {e}."),
      asks=("What value is stored in its exponent field, read as an unsigned integer?",
            "What is its biased exponent?",
            "Which number appears in its exponent field?"))

# --- topic 6: discrete mathematics -------------------------------------------
_kind("medal_arrangements", topic=6, params={"n": list(range(8, 39))},
      solve=lambda v: v["n"] * (v["n"] - 1) * (v["n"] - 2),
      mistakes=lambda v: [v["n"] * (v["n"] - 1) * (v["n"] - 2) // 6, v["n"] ** 3,
                          (v["n"] - 1) * (v["n"] - 2) * (v["n"] - 3)],
      data=("A contest has {n} finalists, and a gold, a silver and a bronze medal go to three different finalists.",
            "Gold, silver and bronze medals are to be awarded among {n} finalists, one medal per person.",
            "Three distinct medals, gold, silver and bronze, will be shared out among {n} finalists, nobody getting two."),
      asks=("In how many ways can the medals be awarded?",
            "How many different medal outcomes are possible?",
            "Count the possible ways to hand out the medals."))

_kind("handshakes", topic=6, params={"n": list(range(12, 43))},
      solve=lambda v: v["n"] * (v["n"] - 1) // 2,
      mistakes=lambda v: [v["n"] * (v["n"] - 1), v["n"] * v["n"] // 2, (v["n"] - 1) * (v["n"] - 2) // 2],
      data=("At a meeting of {n} delegates, every pair of delegates shakes hands exactly once.",
            "There are {n} people at a reception, and each person shakes hands once with every other person.",
            "Each of the {n} guests at a dinner shakes hands with every other guest exactly once."),
      asks=("How many handshakes take place?",
            "What is the total number of handshakes?",
            "How many handshakes happen altogether?"))

_kind("pigeonhole_min", topic=6, params={"k": [2, 3, 4, 5, 6, 7], "m": [5, 6, 7, 8, 9, 10, 11, 12]},
      solve=lambda v: (v["k"] - 1) * v["m"] + 1,
      mistakes=lambda v: [v["k"] * v["m"], (v["k"] - 1) * v["m"], v["k"] * v["m"] + 1],
      data=("Every student in a hall is assigned to one of {m} lab batches.",
            "A university places each of its students in exactly one of {m} lab batches.",
            "Every student must join exactly one of {m} lab batches."),
      asks=("What is the smallest number of students that guarantees some batch has at least {k} students?",
            "How many students must there be to be sure that at least {k} share a batch?",
            "What is the least number of students that forces {k} or more into one batch?"))

# --- topic 7: theory of computation ------------------------------------------
_kind("dfa_divisibility", topic=7, params={"k": list(range(3, 64, 2))},
      solve=lambda v: v["k"],
      mistakes=lambda v: [v["k"] + 1, 2 * v["k"], v["k"] - 1],
      data=("A DFA reads a binary number from its most significant bit and must accept exactly the multiples of {k}.",
            "Binary strings are read left to right, and a DFA should accept those whose value is divisible by {k}.",
            "A DFA is to recognise binary numerals, read most significant bit first, whose value is divisible by {k}."),
      asks=("How many states does the minimal DFA have?",
            "What is the smallest possible number of states?",
            "How many states are needed at minimum?"))

_kind("strings_fixed_first", topic=7, params={"a": [2, 3], "n": list(range(5, 21))},
      solve=lambda v: v["a"] ** (v["n"] - 1),
      mistakes=lambda v: [v["a"] ** v["n"], v["a"] ** (v["n"] - 2), v["a"] ** (v["n"] - 1) - 1],
      data=("Consider all strings of length {n} over an alphabet of {a} symbols.",
            "Words of exactly {n} characters are formed from an alphabet with {a} letters.",
            "An alphabet has {a} symbols, and strings of length {n} are built from it."),
      asks=("How many of these strings begin with one particular fixed symbol?",
            "How many such strings start with a given symbol?",
            "Count the strings whose first symbol is fixed in advance."))

_kind("subset_construction", topic=7, params={"n": list(range(5, 36))},
      solve=lambda v: 2 ** v["n"],
      mistakes=lambda v: [2 ** v["n"] - 1, v["n"] ** 2, 2 * v["n"]],
      data=("An NFA with {n} states is converted to a DFA by the subset construction.",
            "The subset construction is applied to a nondeterministic automaton that has {n} states.",
            "A lexer generator turns an NFA of {n} states into an equivalent DFA."),
      asks=("What is the largest number of DFA states that can result, counting the empty set?",
            "At most how many states can the resulting DFA have, including the dead state?",
            "What upper bound on the number of DFA states does the construction give?"),
      unit="states")

# --- topic 8: software engineering -------------------------------------------
_kind("cyclomatic", topic=8, params={"E": [14, 16, 18, 20, 22, 24], "N": [8, 9, 10, 11, 12, 13]},
      solve=lambda v: v["E"] - v["N"] + 2,
      mistakes=lambda v: [v["E"] - v["N"], v["E"] - v["N"] + 1, v["E"] + v["N"] - 2],
      data=("A function's control-flow graph has {E} edges and {N} nodes in one connected component.",
            "Static analysis of a method reports a connected control-flow graph of {N} nodes joined by {E} edges.",
            "The control-flow graph of a single procedure contains {E} edges and {N} nodes."),
      asks=("What is its cyclomatic complexity?",
            "What value does McCabe's metric give?",
            "How many linearly independent paths does it have?"))

_kind("boundary_value_cases", topic=8, params={"n": list(range(2, 33))},
      solve=lambda v: 4 * v["n"] + 1,
      mistakes=lambda v: [6 * v["n"] + 1, 4 * v["n"], 2 * v["n"] + 1],
      data=("A function takes {n} independent input variables, each with its own valid range.",
            "Boundary value analysis is planned for a module with {n} numeric inputs.",
            "A form validates {n} separate numeric fields, each with its own valid range."),
      asks=("Under the single-fault assumption, how many test cases does basic boundary value analysis produce?",
            "How many test cases does standard boundary value analysis give when one input varies at a time?",
            "Using minimum, just above minimum, nominal, just below maximum and maximum values for one variable at a time, how many test cases result?"),
      unit="test cases")

_kind("communication_paths", topic=8, params={"n": list(range(5, 36))},
      solve=lambda v: v["n"] * (v["n"] - 1) // 2,
      mistakes=lambda v: [v["n"] * (v["n"] - 1), v["n"] - 1, v["n"] * v["n"]],
      data=("A project team has {n} developers, and any two of them may need to talk.",
            "Brooks's law worries a manager whose team has grown to {n} people.",
            "A module is maintained by {n} engineers, and each pair of them forms a possible communication channel."),
      asks=("How many pairwise communication paths exist?",
            "How many distinct communication channels can form?",
            "What is the number of possible two-person links?"))

# --- topic 9: cyber security -------------------------------------------------
_kind("brute_force_average", topic=9, params={"k": list(range(20, 51))}, power_of_two=True,
      solve=lambda v: v["k"] - 1,
      mistakes=lambda v: [v["k"], v["k"] - 2, v["k"] + 1],
      data=("A cipher uses {k}-bit keys, and an attacker tries the keys in random order without repeats.",
            "An attacker brute-forces a {k}-bit secret key, testing each key once.",
            "Exhaustive search is run against a block cipher whose key length is {k} bits."),
      asks=("On average, how many keys must be tried before the right one is found?",
            "What is the expected number of trials?",
            "How many guesses does the attack need on average?"))

_kind("password_entropy", topic=9, params={"N": [2, 4, 8, 16, 32, 64], "L": list(range(6, 15))},
      solve=lambda v: v["L"] * (v["N"].bit_length() - 1),
      mistakes=lambda v: [v["L"] * v["N"], v["L"] + v["N"].bit_length() - 1, (v["L"] - 1) * (v["N"].bit_length() - 1)],
      data=("Passwords are exactly {L} characters long, each drawn uniformly at random from an alphabet of {N} symbols.",
            "A random password generator picks {L} symbols independently from a set of {N} characters.",
            "Each of the {L} characters of a randomly generated code comes from {N} equally likely symbols."),
      asks=("What is the entropy of one such password?",
            "How many bits of entropy does one password have?",
            "What is the password's strength measured as entropy?"),
      unit="bits")

_kind("rsa_totient", topic=9, params={"p": [11, 13, 17, 19, 23], "q": [29, 31, 37, 41, 43, 47, 53]},
      solve=lambda v: (v["p"] - 1) * (v["q"] - 1),
      mistakes=lambda v: [v["p"] * v["q"], (v["p"] + 1) * (v["q"] + 1), v["p"] * v["q"] - 1],
      data=("RSA key generation picks the primes p = {p} and q = {q}.",
            "An RSA modulus is built from the two primes {p} and {q}.",
            "A small RSA example uses p = {p} and q = {q}."),
      asks=("What is Euler's totient of the modulus n = pq?",
            "What value of phi(n) is used when choosing the exponents?",
            "Compute phi(n) for this key."))
