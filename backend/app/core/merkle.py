"""Merkle tree for the assignment ledger (CLAUDE.md section 8).

Hashing is domain-separated so a leaf can never be passed off as an internal node:
    leaf hash = sha256(0x00 || leaf)
    node hash = sha256(0x01 || left || right)

Odd node rule: when a level has an odd number of nodes, the last one is PROMOTED
unchanged to the next level. It is not duplicated, because duplicating lets two
different leaf lists produce the same root (the CVE-2012-2459 problem in Bitcoin).
A promoted node simply has no sibling at that level, so its proof skips that level.

Proof format: a list of (sibling_hash, sibling_is_left) from the leaf up to the root.
"""

from dataclasses import dataclass

from app.core.crypto import sha256

_LEAF = b"\x00"
_NODE = b"\x01"


def leaf_hash(leaf: bytes) -> bytes:
    return sha256(_LEAF + leaf)


def node_hash(left: bytes, right: bytes) -> bytes:
    return sha256(_NODE + left + right)


@dataclass(frozen=True)
class MerkleTree:
    levels: list[list[bytes]]  # levels[0] = leaf hashes, levels[-1] = [root]

    @property
    def root(self) -> bytes:
        return self.levels[-1][0]

    @property
    def size(self) -> int:
        return len(self.levels[0])


def build(leaves: list[bytes]) -> MerkleTree:
    if not leaves:
        raise ValueError("A Merkle tree needs at least one leaf.")
    levels = [[leaf_hash(leaf) for leaf in leaves]]
    while len(levels[-1]) > 1:
        current = levels[-1]
        nxt = [node_hash(current[i], current[i + 1]) for i in range(0, len(current) - 1, 2)]
        if len(current) % 2 == 1:
            nxt.append(current[-1])  # promote the odd node
        levels.append(nxt)
    return MerkleTree(levels=levels)


def proof(tree: MerkleTree, index: int) -> list[tuple[bytes, bool]]:
    if not 0 <= index < tree.size:
        raise IndexError(f"Leaf index {index} is outside 0..{tree.size - 1}.")
    path: list[tuple[bytes, bool]] = []
    for level in tree.levels[:-1]:
        sibling = index ^ 1
        if sibling < len(level):
            path.append((level[sibling], sibling < index))
        index //= 2
    return path


def verify(leaf: bytes, path: list[tuple[bytes, bool]], root: bytes) -> bool:
    h = leaf_hash(leaf)
    for sibling, sibling_is_left in path:
        h = node_hash(sibling, h) if sibling_is_left else node_hash(h, sibling)
    return h == root
