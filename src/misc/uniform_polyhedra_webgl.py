"""Generate a standalone WebGL2 HTML atlas of 80 uniform polyhedra.
All geometry is computed internally. Requires numpy and scipy only.
Run: python uniform_polyhedra_webgl_optimized.py
"""

import argparse
import base64
import colorsys
import json
import math
from fractions import Fraction as Q
from functools import lru_cache
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree

# Uniform polyhedra catalogue: name -> Wythoff symbol, in U1–U80 order.
# https://www.mathconsult.ch/static/unipoly/list.html
# U75 is the non-Wythoffian exception; its special construction is handled in vertex_figure().
POLYHEDRA = {
    "Tetrahedron": "3|2 3",
    "Truncated tetrahedron": "2 3|3",
    "Octahemioctahedron": "3/2 3|3",
    "Tetrahemihexahedron": "3/2 3|2",
    "Octahedron": "4|2 3",
    "Cube": "3|2 4",
    "Cuboctahedron": "2|3 4",
    "Truncated octahedron": "2 4|3",
    "Truncated cube": "2 3|4",
    "Rhombicuboctahedron": "3 4|2",
    "Truncated cuboctahedron": "2 3 4|",
    "Snub cube": "|2 3 4",
    "Small cubicuboctahedron": "3/2 4|4",
    "Great cubicuboctahedron": "3 4|4/3",
    "Cubohemioctahedron": "4/3 4|3",
    "Cubitruncated cuboctahedron": "4/3 3 4|",
    "Great rhombicuboctahedron": "3/2 4|2",
    "Small rhombihexahedron": "3/2 2 4|",
    "Stellated truncated hexahedron": "2 3|4/3",
    "Great truncated cuboctahedron": "4/3 2 3|",
    "Great rhombihexahedron": "4/3 3/2 2|",
    "Icosahedron": "5|2 3",
    "Dodecahedron": "3|2 5",
    "Icosidodecahedron": "2|3 5",
    "Truncated icosahedron": "2 5|3",
    "Truncated dodecahedron": "2 3|5",
    "Rhombicosidodecahedron": "3 5|2",
    "Truncated icosidodecahedron": "2 3 5|",
    "Snub dodecahedron": "|2 3 5",
    "Small ditrigonal icosidodecahedron": "3|5/2 3",
    "Small icosicosidodecahedron": "5/2 3|3",
    "Small snub icosicosidodecahedron": "|5/2 3 3",
    "Small dodecicosidodecahedron": "3/2 5|5",
    "Small stellated dodecahedron": "5|2 5/2",
    "Great dodecahedron": "5/2|2 5",
    "Dodecadodecahedron": "2|5/2 5",
    "Truncated great dodecahedron": "2 5/2|5",
    "Rhombidodecadodecahedron": "5/2 5|2",
    "Small rhombidodecahedron": "2 5/2 5|",
    "Snub dodecadodecahedron": "|2 5/2 5",
    "Ditrigonal dodecadodecahedron": "3|5/3 5",
    "Great ditrigonal dodecicosidodecahedron": "3 5|5/3",
    "Small ditrigonal dodecicosidodecahedron": "5/3 3|5",
    "Icosidodecadodecahedron": "5/3 5|3",
    "Icositruncated dodecadodecahedron": "5/3 3 5|",
    "Snub icosidodecadodecahedron": "|5/3 3 5",
    "Great ditrigonal icosidodecahedron": "3/2|3 5",
    "Great icosicosidodecahedron": "3/2 5|3",
    "Small icosihemidodecahedron": "3/2 3|5",
    "Small dodecicosahedron": "3/2 3 5|",
    "Small dodecahemidodecahedron": "5/4 5|5",
    "Great stellated dodecahedron": "3|2 5/2",
    "Great icosahedron": "5/2|2 3",
    "Great icosidodecahedron": "2|5/2 3",
    "Great truncated icosahedron": "2 5/2|3",
    "Rhombicosahedron": "2 5/2 3|",
    "Great snub icosidodecahedron": "|2 5/2 3",
    "Small stellated truncated dodecahedron": "2 5|5/3",
    "Truncated dodecadodecahedron": "5/3 2 5|",
    "Inverted snub dodecadodecahedron": "|5/3 2 5",
    "Great dodecicosidodecahedron": "5/2 3|5/3",
    "Small dodecahemicosahedron": "5/3 5/2|3",
    "Great dodecicosahedron": "5/3 5/2 3|",
    "Great snub dodecicosidodecahedron": "|5/3 5/2 3",
    "Great dodecahemicosahedron": "5/4 5|3",
    "Great stellated truncated dodecahedron": "2 3|5/3",
    "Great rhombicosidodecahedron": "5/3 3|2",
    "Great truncated icosidodecahedron": "5/3 2 3|",
    "Great inverted snub icosidodecahedron": "|5/3 2 3",
    "Great dodecahemidodecahedron": "5/3 5/2|5/3",
    "Great icosihemidodecahedron": "3/2 3|5/3",
    "Small retrosnub icosicosidodecahedron": "|3/2 3/2 5/2",
    "Great rhombidodecahedron": "3/2 5/3 2|",
    "Great retrosnub icosidodecahedron": "|3/2 5/3 2",
    "Great dirhombicosidodecahedron": "|3/2 5/3 3 5/2",
    "Pentagonal prism": "2 5|2",
    "Pentagonal antiprism": "|2 2 5",
    "Pentagrammic prism": "2 5/2|2",
    "Pentagrammic antiprism": "|2 2 5/2",
    "Pentagrammic crossed antiprism": "|2 2 5/3",
}
# Derived lookup for the existing U-index based geometry and validation code.
CATALOG = tuple(POLYHEDRA.items())

EPS = 1e-8  # normalized geometric tolerance for clipping
VERTEX_TOL = 2e-6
FACE_CLOSURE_TOL = 2e-5
MAX_ANGLE_ITERATIONS = 200
MAX_FACE_STEPS = 20
MAX_VERTICES = 120
MIN_TRIANGLE_AREA2 = 1e-10


def cycle_key(face) -> tuple[int, ...]:
    """Undirected boundary cycle, not a mere set of vertices."""
    f = tuple(int(i) for i in face)
    # Face cycles contain distinct vertices. Only the two orientations
    # beginning at the smallest vertex can be lexicographically minimal.
    smallest = min(f)
    if f.count(smallest) != 1:
        raise ValueError("Repeated minimum vertex in face cycle")
    k = f.index(smallest)
    forward = f[k:] + f[:k]
    return min(forward, forward[:1] + forward[:0:-1])


def edge_key(a, b) -> tuple[int, int]:
    a, b = int(a), int(b)
    return (a, b) if a <= b else (b, a)


@dataclass
class Mesh:
    v: np.ndarray
    f: list[tuple[int, ...]]
    e: list[tuple[int, int]]

    @classmethod
    def make(cls, vertices, faces, edges=()):
        v = np.asarray(vertices, dtype=float)
        if v.ndim != 2 or v.shape[1] != 3 or not len(v) or not np.isfinite(v).all():
            raise ValueError("Invalid 3D vertices")
        v = v - v.mean(axis=0)
        radius = np.linalg.norm(v, axis=1).max()
        if radius <= 0:
            raise ValueError("Degenerate vertex set")
        v /= radius
        f = sorted({cycle_key(face) for face in faces if len(face) >= 3})
        e = {edge_key(*edge) for edge in edges}
        e.update(
            edge_key(a, b) for face in f for a, b in zip(face, face[1:] + face[:1])
        )
        if (
            not f
            or not e
            or any(len(set(face)) != len(face) for face in f)
            or any(i < 0 or i >= len(v) for element in (*f, *e) for i in element)
        ):
            raise ValueError("Invalid face indices or empty model")
        if cKDTree(v).query_pairs(1e-7):
            raise ValueError("Coincident vertices: ambiguous geometric action")
        return cls(v, f, sorted(e))


# Published V,E,F counts used only for validation, never to create geometry.
# https://en.wikipedia.org/wiki/List_of_uniform_polyhedra
EXPECTED_VEF = [
    tuple(map(int, t.split(",")))
    for t in (
        "4,6,4 12,18,8 12,24,12 6,12,7 6,12,8 8,12,6 12,24,14 24,36,14 24,36,14 24,48,26 "
        "48,72,26 24,60,38 24,48,20 24,48,20 12,24,10 48,72,20 24,48,26 24,48,18 24,36,14 48,72,26 "
        "24,48,18 12,30,20 20,30,12 30,60,32 60,90,32 60,90,32 60,120,62 120,180,62 60,150,92 20,60,32 "
        "60,120,52 60,180,112 60,120,44 12,30,12 12,30,12 30,60,24 60,90,24 60,120,54 60,120,42 60,150,84 "
        "20,60,24 60,120,44 60,120,44 60,120,44 120,180,44 60,180,104 20,60,32 60,120,52 30,60,26 60,120,32 "
        "30,60,18 20,30,12 12,30,20 30,60,32 60,90,32 60,120,50 60,150,92 60,90,24 120,180,54 60,150,84 "
        "60,120,44 30,60,22 60,120,32 60,180,104 30,60,22 60,90,32 60,120,62 120,180,62 60,150,92 30,60,18 "
        "30,60,26 60,180,112 60,120,42 60,150,92 60,240,124 10,15,7 10,20,12 10,15,7 10,20,12 10,20,12"
    ).split()
]
assert len(POLYHEDRA) == len(EXPECTED_VEF) == 80

# Python implementation of spherical vertex-figure propagation,
# following the mathematical method in Zvi Har'El, Uniform Solution for
# Uniform Polyhedra, Geometriae Dedicata 47 (1993), 57–110.
# The snub parity and exceptional vertex figures follow the Kaleido algorithm.
# https://gist.github.com/alex-xia-xia/935e5a6902a8555eeab7c755022da030


def complement(n):
    return n / (n - 1)


def vertex_figure(index):
    """Return ordered signed face parameters, spherical angles and snub flags."""
    _, symbol = CATALOG[index - 1]
    if index == 75:
        symbol = "|5/3 3 5/2"
    left, right = symbol.split("|")
    a, b = [Q(x) for x in left.split()], [Q(x) for x in right.split()]
    snub = not a
    even = None
    if len(a) == 1:
        seq = b * a[0].numerator
        weights = {n: count / a[0].denominator for n, count in Counter(seq).items()}
    elif len(a) == 2:
        seq = [2 * b[0], a[0], 2 * b[0], a[1]]
        weights = Counter(seq)
    elif len(a) == 3:
        seq = [2 * n for n in a]
        weights = Counter(seq)
        exceptional = [
            2 * n
            for i, n in enumerate(a)
            if n.denominator % 2 == 0 and a[(i + 1) % 3] != a[(i + 2) % 3]
        ]
        if exceptional:
            even = exceptional[0]
    else:
        seq = [n for q in b for n in (Q(3), q)]
        weights = Counter(seq)
    flags = [int(i % 2 == 0) for i in range(len(seq))] if snub else None
    if snub:
        flags = [f for n, f in zip(seq, flags) if n != 2]
    seq = [n for n in seq if n != 2]
    weights.pop(Q(2), None)
    types = sorted(weights, reverse=True)
    m = np.array([weights[n] for n in types], float)
    cosines = np.cos(np.pi / np.array(types, float))
    gamma = np.pi / 2 - np.pi / np.array(types, float)
    if len(types) == 1:
        gamma[0] = np.pi / m[0]
    else:
        for _ in range(MAX_ANGLE_ITERATIONS):
            delta = np.pi - m @ gamma
            if abs(delta) < 2e-14:
                break
            tangent = np.tan(gamma)
            gamma[0] += delta * tangent[0] / (m @ tangent)
            if not 0 < gamma[0] < np.pi + 1e-12:
                raise ValueError(f"U{index}: spherical angle out of range")
            ca = cosines[0] / np.sin(gamma[0])
            ratio = cosines[1:] / ca
            if np.max(np.abs(ratio)) > 1 + 1e-10:
                raise ValueError(f"U{index}: impossible spherical angle")
            gamma[1:] = np.arcsin(np.clip(ratio, -1, 1))
        else:
            raise ValueError(f"U{index}: spherical angle solve did not converge")
    ca = cosines[0] / np.sin(gamma[0])
    angles = dict(zip(types, gamma))
    if even is not None:
        # Crossed vertex figure: remove the degenerate doubled face and
        # introduce the retrograde copies of the two remaining face types.
        p, q = [n for n in types if n != even]
        seq = [p, q, complement(p), complement(q)]
        angles[complement(p)] = -angles[p]
        angles[complement(q)] = -angles[q]
    if index == 75:
        # Replace snub triangles with equatorial squares, and insert the
        # retrograde triangle. Keep the regular face order of the parent.
        seq = [Q(4), b[0], Q(4), b[1], Q(4), b[2], Q(4), Q(3, 2)]
        flags = [1, 0] * 4
        angles[Q(4)] = np.pi / 2
        angles[Q(3, 2)] = -angles[Q(3)]
    return seq, np.array([angles[n] for n in seq]), flags, float(ca)


def rotate_about(v, axis, theta):
    """Rodrigues formula; axis is a unit vector."""
    c, s = np.cos(theta), np.sin(theta)
    return c * v + s * np.cross(axis, v) + (1 - c) * (axis @ v) * axis


def generate_mesh(index: int) -> Mesh:
    """Construct and validate a uniform polyhedron by its one-based U index."""
    if not 1 <= index <= len(CATALOG):
        raise ValueError(f"Unknown U index: {index}")
    seq, gamma, flags, ca = vertex_figure(index)
    M = len(seq)
    ca = np.clip(ca, 0, 1)
    v = [
        np.array([0.0, 0.0, 1.0]),
        np.array([2 * ca * np.sqrt(1 - ca * ca), 0.0, 2 * ca * ca - 1]),
    ]
    adj = [[-2] * M for _ in v]
    starts = [0, 0]
    adj[0][0] = 1
    if flags is None:
        adj[1][0] = -1
        adj[1][-1] = 0
    else:
        adj[1][0] = 0
        starts[1] = 0 if flags[-1] else M - 1
    i = 0
    while i < len(v):
        backwards = adj[i][0] == -1
        direction = -1 if backwards else 1
        slots = range(M - 2, -1, -1) if backwards else range(1, M)
        k = starts[i]
        for j in slots:
            pos = rotate_about(v[adj[i][j - direction]], v[i], direction * 2 * gamma[k])
            pos /= np.linalg.norm(pos)
            ds = np.linalg.norm(np.asarray(v) - pos, axis=1)
            hit = int(np.argmin(ds))
            new = ds[hit] > VERTEX_TOL
            if new:
                hit = len(v)
                v.append(pos)
                adj.append([-2] * M)
                starts.append(0)
                if len(v) > MAX_VERTICES:
                    raise ValueError(f"U{index}: vertex propagation did not close")
            adj[i][j] = hit
            last = k
            k = (k + 1) % M
            if new:
                if flags is None:
                    starts[hit] = k
                    if direction > 0:
                        adj[hit][0] = -1
                        adj[hit][-1] = i
                    else:
                        adj[hit][0] = i
                else:
                    starts[hit] = (
                        last
                        if not flags[last]
                        else ((k + 1) % M if not flags[k] else k)
                    )
                    adj[hit][0] = i
        i += 1
    v = np.asarray(v)
    if any(
        len(set(row)) != M or i in row or any(i not in adj[j] for j in row)
        for i, row in enumerate(adj)
    ):
        raise ValueError(f"U{index}: invalid reciprocal adjacency")
    faces = recover_faces(v, adj, index)
    mesh = Mesh.make(v, faces)
    # A finite uniform polyhedron must have two faces at each edge and a
    # connected vertex link; check geometry and topology independently.
    validate_mesh(mesh, index, adj)
    if (len(mesh.v), len(mesh.e), len(mesh.f)) != EXPECTED_VEF[index - 1]:
        raise ValueError(f"U{index}: counts differ from published V,E,F")
    # Check the face winding-type histogram against the vertex configuration.
    expected = Counter()
    for n in seq:
        k, d = n.numerator, n.denominator
        expected[(k, min(d, k - d))] += Q(len(mesh.v), k)
    actual = Counter(polygon_type(mesh.v[list(f)]) for f in mesh.f)
    if actual != expected:
        raise ValueError(f"U{index}: face-type mismatch: {actual} != {expected}")
    return mesh


def recover_faces(
    vertices: np.ndarray, adjacency: list[list[int]], index: int
) -> set[tuple[int, ...]]:
    """Recover each regular face once from its consecutive vertex corners."""
    tree = cKDTree(vertices)
    faces = set()
    visited = set()
    # A face is determined by three consecutive vertices. Remember all of
    # its corners, so it need not be reconstructed at every incident vertex.
    for b, neighbors in enumerate(adjacency):
        for a, c in zip(neighbors, neighbors[1:] + neighbors[:1]):
            corner = (b, *edge_key(a, c))
            if corner in visited:
                continue
            p, q, r = vertices[[a, b, c]]
            u, w = q - p, r - q
            turn = np.clip(np.dot(u, w) / np.dot(u, u), -1, 1)
            center = (p + r - 2 * turn * q) / (2 * (1 - turn))
            boundary = [a, b, c]
            for _ in range(MAX_FACE_STEPS):
                p, q = vertices[boundary[-2:]]
                nxt = 2 * turn * (q - center) - (p - center) + center
                distance, k = tree.query(nxt)
                k = int(k)
                if distance > FACE_CLOSURE_TOL:
                    raise ValueError(
                        f"U{index}: regular face did not close ({distance})"
                    )
                if k == a:
                    break
                if k in boundary:
                    raise ValueError(f"U{index}: premature face cycle")
                boundary.append(k)
            else:
                raise ValueError(f"U{index}: excessive face size")
            faces.add(cycle_key(boundary))
            visited.update(
                (vertex, *edge_key(boundary[j - 1], boundary[(j + 1) % len(boundary)]))
                for j, vertex in enumerate(boundary)
            )
    return faces


def polygon_type(p: np.ndarray) -> tuple[int, int]:
    """Return (vertex count, unoriented winding step)."""
    k = len(p)
    q = p - p.mean(axis=0)
    cos = np.clip((q[0] @ q[1]) / (q[0] @ q[0]), -1, 1)
    d = int(round(k * np.arccos(cos) / (2 * np.pi)))
    if (
        not 1 <= d < k / 2
        or math.gcd(k, d) != 1
        or abs(cos - np.cos(2 * np.pi * d / k)) > 2e-6
    ):
        raise ValueError("Invalid regular polygon winding step")
    return k, d


def validate_mesh(mesh, index, adj=None):
    v = mesh.v
    inc = Counter()
    links = defaultdict(list)
    a, b = np.asarray(mesh.e).T
    lengths = np.linalg.norm(v[a] - v[b], axis=1)
    if np.ptp(lengths) > 2e-6:
        raise ValueError(f"U{index}: unequal edges")
    for f in mesh.f:
        p = v[list(f)]
        c = p.mean(axis=0)
        q = p - c
        if (
            np.ptp(np.linalg.norm(q, axis=1)) > 2e-6
            or np.linalg.svd(q, compute_uv=False)[-1] > 2e-6
        ):
            raise ValueError(f"U{index}: nonregular/nonplanar face")
        for j, b in enumerate(f):
            a, d = f[j - 1], f[(j + 1) % len(f)]
            inc[edge_key(b, d)] += 1
            links[b].append((a, d))
    if set(inc) != set(mesh.e) or set(inc.values()) != {2}:
        raise ValueError(f"U{index}: edge incidence {Counter(inc.values())}")
    for i, link in links.items():
        graph = defaultdict(set)
        for a, b in link:
            graph[a].add(b)
            graph[b].add(a)
        if any(len(s) != 2 for s in graph.values()):
            raise ValueError(f"U{index}: invalid vertex link")
        seen = set()
        todo = [next(iter(graph))]
        while todo:
            a = todo.pop()
            if a not in seen:
                seen.add(a)
                todo.extend(graph[a] - seen)
        if len(seen) != len(graph):
            raise ValueError(f"U{index}: disconnected vertex link")
        if adj is not None and set(graph) != set(adj[i]):
            raise ValueError(f"U{index}: adjacency mismatch")


def symmetries(
    mesh: Mesh, tol: float = VERTEX_TOL, rotations_only: bool = False
) -> np.ndarray:
    """Enumerate O(3) maps from images of a spanning vertex triple.
    Gram matching -> nearest-neighbour permutation -> verify ALL face cycles and edges.
    No assumption of edge transitivity or face transitivity.
    """
    v = mesh.v
    nv = len(v)
    a = 0
    b = int(np.argmax(np.linalg.norm(np.cross(v[a], v), axis=1)))
    c = int(np.argmax(np.abs(v @ np.cross(v[a], v[b]))))
    B = v[[a, b, c]]
    inv = np.linalg.inv(B)
    G = v @ v.T
    target = B @ B.T
    tree = cKDTree(v)
    result = set()
    proper_rotations = set()
    fs, es = set(mesh.f), set(mesh.e)
    # Precompute Gram masks and avoid recreating face-index arrays per symmetry.
    diag = G.diagonal()
    radial = [np.abs(diag - target[i, i]) < tol for i in range(3)]
    mask01 = np.abs(G - target[0, 1]) < tol
    mask02 = np.abs(G - target[0, 2]) < tol
    mask12 = np.abs(G - target[1, 2]) < tol
    face_indices = [np.asarray(f) for f in mesh.f]
    eye = np.eye(3)
    for i in np.flatnonzero(radial[0]):
        for j in np.flatnonzero(mask01[i] & radial[1]):
            ks = np.flatnonzero(mask02[i] & mask12[j] & radial[2])
            for k in ks:
                R = inv @ v[[i, j, k]]  # row-vector convention: v' = v R
                if np.max(np.abs(R @ R.T - eye)) > 8 * tol:
                    continue
                d, p = tree.query(v @ R)
                if d.max() > tol or len(set(p)) != nv:
                    continue
                key = tuple(map(int, p))
                if key in result:
                    continue
                if any(cycle_key(p[f]) not in fs for f in face_indices):
                    continue
                if any(edge_key(p[x], p[y]) not in es for x, y in mesh.e):
                    continue
                result.add(key)
                if np.linalg.det(R) > 0:
                    proper_rotations.add(key)
    if not result or len({p[0] for p in result}) != nv:
        raise ValueError(
            "Symmetry enumeration did not recover vertex transitivity; check geometric precision/tolerance."
        )
    # Finite permutation group closure, not just a collection of approximate matches.
    # Compose in NumPy, then check every product against the original set.
    ordered = np.asarray(sorted(result), dtype=np.intp)
    for p in ordered:
        if any(tuple(q) not in result for q in p[ordered].tolist()):
            raise ValueError("Recovered symmetries are not closed under composition.")
    # The full orthogonal symmetry group must be vertex-transitive; its
    # orientation-preserving subgroup need not be (e.g. U11 and U28).
    if rotations_only:
        return np.asarray(sorted(proper_rotations), dtype=np.intp)
    return ordered


def orbits(elements, perms, key):
    remaining = set(elements)
    classes = []
    while remaining:
        seed = min(remaining)
        orbit = {key(image) for image in perms[:, seed]}
        if not orbit <= remaining:
            raise ValueError("Invalid orbit partition")
        remaining -= orbit
        classes.append(sorted(orbit))
    # Largest class first; deterministic tie break. Orbit number is local to each model.
    classes.sort(key=lambda o: (-len(o), o[0]))
    return {x: i for i, o in enumerate(classes) for x in o}, [len(o) for o in classes]


FACE_COLORS = [
    "#56a5d8",
    "#e89c52",
    "#62b993",
    "#b68bd2",
    "#e57083",
    "#d3b64e",
    "#62c4c7",
    "#9ba9e2",
]
EDGE_COLORS = [
    "#224761",
    "#b55225",
    "#267858",
    "#7542a2",
    "#b52e56",
    "#8b720b",
    "#007f86",
    "#354bb3",
]


def rgb(h: str) -> np.ndarray:
    return np.frombuffer(bytes.fromhex(h.removeprefix("#")), dtype=np.uint8) / 255


@lru_cache(maxsize=None)
def palette(i, edge=False):
    colors = EDGE_COLORS if edge else FACE_COLORS
    if i < len(colors):
        color = rgb(colors[i])
    else:
        color = np.array(
            colorsys.hls_to_rgb((i * 0.61803398875) % 1, 0.36 if edge else 0.63, 0.65)
        )
    color.setflags(write=False)
    return color


def unit(a: np.ndarray) -> np.ndarray:
    return a / np.linalg.norm(a)


def split_poly(p, n, d):
    """Split a convex polygon by a plane; keep boundary vertices in both halves."""
    s = p @ n - d
    if s.min() >= -EPS:
        return p, None
    if s.max() <= EPS:
        return None, p
    out = [[], []]
    for i, a in enumerate(p):
        j = (i + 1) % len(p)
        b = p[j]
        x = s[i]
        y = s[j]
        if x >= -EPS:
            out[0].append(a)
        if x <= EPS:
            out[1].append(a)
        if (x > EPS and y < -EPS) or (x < -EPS and y > EPS):
            z = a + (b - a) * x / (x - y)
            out[0].append(z)
            out[1].append(z)
    return tuple(np.array(q) if len(q) >= 3 else None for q in out)


def normal_of(p: np.ndarray) -> np.ndarray:
    centered = p - p.mean(axis=0)
    _, _, vh = np.linalg.svd(centered, full_matrices=False)
    n = vh[-1]
    if np.max(np.abs(centered @ n)) > 2e-6:
        raise ValueError("Non-planar face in generated mesh")
    return n


def face_cells(p, rule="nonzero"):
    """Decompose a regular polygon/star into convex planar cells by its edge lines.
    Select cells by winding number; no artificial diagonals are rendered.
    """
    center = p.mean(axis=0)
    n = normal_of(p)
    u = unit(p[0] - center)
    w = np.cross(n, u)
    centered = p - center
    q = np.column_stack((centered @ u, centered @ w))
    order = np.argsort(np.arctan2(q[:, 1], q[:, 0]))
    hull = q[order]
    # All vertices of a regular polygon lie on its circumcircle.
    cells = [hull]
    for a, b in zip(q, np.roll(q, -1, axis=0)):
        h = unit(np.array([b[1] - a[1], a[0] - b[0]]))
        d = a @ h
        cells = [
            part
            for cell in cells
            for part in split_poly(cell, h, d)
            if part is not None
        ]
    out = []
    for cell in cells:
        a = q - cell.mean(axis=0)
        b = np.roll(a, -1, axis=0)
        angle = np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], np.sum(a * b, axis=1))
        winding = int(round(angle.sum() / (2 * np.pi)))
        if winding != 0 if rule == "nonzero" else winding % 2 != 0:
            out.append(center + cell[:, 0, None] * u + cell[:, 1, None] * w)
    return out, n


def pack(rows: np.ndarray) -> str:
    return base64.b64encode(np.asarray(rows, dtype="<f4").tobytes()).decode("ascii")


def gpu_mesh(index: int, args: argparse.Namespace) -> dict:
    mesh = generate_mesh(index)
    perms = symmetries(mesh, args.tol, args.rotations_only)
    fo, fc = orbits(mesh.f, perms, cycle_key)
    eo, ec = orbits(mesh.e, perms, lambda e: edge_key(*e))
    triangles = []
    for f in mesh.f:
        p = mesh.v[list(f)]
        # A regular convex polygon is already a cell. A star polygon is
        # decomposed into disjoint convex cells according to its winding rule.
        # This is a per-face triangulation, NOT a 3D BSP or visibility split.
        if polygon_type(p)[1] == 1:
            cells, n = [p], normal_of(p)
        else:
            cells, n = face_cells(p, args.fill_rule)
        if np.dot(n, p.mean(axis=0)) < 0:
            n = -n
        color = palette(fo[f])
        for q in cells:
            # Fan triangulation in one array operation, preserving winding
            # and the original degenerate-triangle threshold.
            a = np.broadcast_to(q[0], q[1:-1].shape)
            b, c = q[1:-1], q[2:]
            valid = np.linalg.norm(np.cross(b - a, c - a), axis=1) >= MIN_TRIANGLE_AREA2
            positions = np.stack((a, b, c), axis=1)[valid].reshape(-1, 3)
            attributes = np.broadcast_to(np.r_[n, color], (len(positions), 6))
            triangles.append(np.column_stack((positions, attributes)))
    triangles = np.concatenate(triangles)
    endpoints = mesh.v[np.asarray(mesh.e)].reshape(-1, 6)
    colors = np.asarray([palette(eo[e], True) for e in mesh.e])
    edges = np.column_stack((endpoints, colors))
    if not len(triangles) or len(triangles) % 3 or len(edges) != len(mesh.e):
        raise ValueError(f"U{index}: invalid GPU mesh")
    name, symbol = CATALOG[index - 1]
    return dict(
        id=f"U{index:02d}",
        name=name,
        symbol=symbol,
        faces=pack(triangles),
        edges=pack(edges),
        nv=len(mesh.v),
        ne=len(mesh.e),
        nf=len(mesh.f),
        group=len(perms),
        faceOrbits=len(fc),
        edgeOrbits=len(ec),
        triangleCount=len(triangles) // 3,
    )


HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>80 Uniform Polyhedra</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#fff;color:#182e3b;font-family:system-ui,Arial,sans-serif}
main{width:100%;max-width:800px;min-width:0;margin:0 auto;padding:22px 18px 28px}
h1{text-align:center;font-family:"EB Garamond",Garamond,Georgia,serif;font-size:clamp(24px,4vw,35px);font-weight:400;letter-spacing:0.01em;margin:0 0 22px;padding:0 0 16px;border-bottom:1px solid #c9d6dc}
#atlas{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px}
.tile{min-width:0;margin:0;border:1px solid #e0e8ec;background:#f9fbfc;border-radius:9px;overflow:hidden}
canvas{display:block;width:100%;aspect-ratio:1 / 1;cursor:grab;touch-action:none;outline-offset:-3px;user-select:none}
canvas.dragging{cursor:grabbing}figcaption{display:flex;align-items:center;justify-content:center;min-height:46px;text-align:center;font-family:"STIX Two Math","Cambria Math","Latin Modern Math",serif;font-size:clamp(12px,2.1vw,17px);font-weight:400;padding:2px 1px 8px;white-space:nowrap;line-height:1.2}figcaption math{font-family:"STIX Two Math","Cambria Math","Latin Modern Math",math;font-size:inherit;font-weight:400}
#error{padding:16px;border:1px solid #b55;color:#822;white-space:pre-wrap}#error[hidden]{display:none}
@media(max-width:600px){main{padding:12px 5px}#atlas{gap:3px}figcaption{font-size:clamp(8px,2.6vw,14px);min-height:36px;padding:2px 0 6px}.tile{border-radius:4px}}
</style></head><body><main><h1>80 Uniform Polyhedra</h1><div id="error" role="alert" hidden></div><section id="atlas" aria-label="Uniform polyhedra, 5 columns and 16 rows"></section></main>
<script id="mesh-data" type="application/json">__MODELS__</script>
<script>
'use strict';
(() => {
const models=JSON.parse(document.getElementById('mesh-data').textContent);
const cfg=__CONFIG__;
const atlas=document.getElementById('atlas');
const fail=message=>{const e=document.getElementById('error');e.hidden=false;e.textContent=message;};
// Native MathML: no external libraries or network requests.
const MATH_NS='http://www.w3.org/1998/Math/MathML';
function mathNode(tag,value){const n=document.createElementNS(MATH_NS,tag);if(value!==undefined)n.textContent=value;return n;}
function formatSymbol(symbol){
  const math=mathNode('math');math.setAttribute('aria-label',symbol);
  const row=mathNode('mrow');math.append(row);
  for(const token of symbol.match(/\d+(?:\/\d+)?|\|/g)||[]){
    if(row.childNodes.length){const space=mathNode('mspace');space.setAttribute('width','0.18em');row.append(space);}
    if(token==='|'){const bar=mathNode('mo','|');bar.setAttribute('stretchy','false');bar.setAttribute('lspace','0em');bar.setAttribute('rspace','0em');row.append(bar);}
    else if(token.includes('/')){const [a,b]=token.split('/');const frac=mathNode('mfrac');frac.append(mathNode('mn',a),mathNode('mn',b));row.append(frac);}
    else row.append(mathNode('mn',token));
  }
  return math;
}
const tiles=models.map(m=>{
  const figure=document.createElement('figure');figure.className='tile';figure.id=m.id;
  const canvas=document.createElement('canvas');canvas.tabIndex=0;
  canvas.setAttribute('aria-label',`${m.name}, ${m.symbol}. Drag to rotate; double-click to reset. Arrow keys also rotate.`);
  canvas.title=`${m.name} (${m.id})\nV=${m.nv}, E=${m.ne}, F=${m.nf}\nDrag to rotate · Double-click to reset`;
  const cap=document.createElement('figcaption');cap.append(formatSymbol(m.symbol));
  figure.append(canvas,cap);atlas.append(figure);return {m,canvas,ctx:canvas.getContext('2d',{alpha:false})};
});
// One shared GPU renderer. The 80 visible canvases are 2D presentation surfaces;
// copying the completed frame synchronously avoids 80 competing WebGL contexts.
const work=document.createElement('canvas');
const gl=work.getContext('webgl2',{alpha:false,depth:true,antialias:true,preserveDrawingBuffer:true});
if(!gl){fail('WebGL 2 is unavailable. Enable hardware acceleration or try a browser with WebGL 2 support.');return;}
work.addEventListener('webglcontextlost',e=>{e.preventDefault();fail('WebGL context lost. Reload the page to restore the renderer.');});
const faceVS=`#version 300 es
precision highp float;
layout(location=0) in vec3 aPosition;
layout(location=1) in vec3 aNormal;
layout(location=2) in vec3 aColor;
uniform mat3 uRotation;
uniform vec2 uScale;
out vec3 vNormal;
out vec3 vColor;
void main(){vec3 p=uRotation*aPosition;gl_Position=vec4(p.xy*uScale,-0.48*p.z,1.0);vNormal=uRotation*aNormal;vColor=aColor;}`;
const faceFS=`#version 300 es
precision highp float;
in vec3 vNormal;
in vec3 vColor;
out vec4 fragColor;
void main(){vec3 n=normalize(vNormal);if(n.z<0.0)n=-n;
 vec3 light=normalize(vec3(-0.52,0.66,1.0));vec3 fill=normalize(vec3(0.7,-0.35,0.65));
 float diffuse=max(dot(n,light),0.0);float bounce=max(dot(n,fill),0.0);
 float spec=0.16*pow(max(dot(n,normalize(light+vec3(0.0,0.0,1.0))),0.0),24.0);
 vec3 color=vColor*(0.60+0.33*diffuse+0.13*bounce)+(1.0-vColor)*(0.09+spec);
 fragColor=vec4(clamp(color,0.0,1.0),1.0);}`;
// Each original edge is an instanced screen-space quad (no triangulation lines).
// Interpolated Z participates in the SAME depth buffer as the face triangles.
const edgeVS=`#version 300 es
precision highp float;
layout(location=0) in vec3 aStart;
layout(location=1) in vec3 aEnd;
layout(location=2) in vec3 aColor;
uniform mat3 uRotation;
uniform vec2 uScale;
uniform vec2 uViewport;
uniform float uWidth;
out vec3 vColor;
void main(){
 vec3 a=uRotation*aStart,b=uRotation*aEnd;
 vec2 ap=a.xy*uScale,bp=b.xy*uScale;
 vec2 d=(bp-ap)*uViewport*0.5;
 vec2 perpendicular=length(d)>0.00001?normalize(vec2(-d.y,d.x)):vec2(0.0,1.0);
 vec2 offset=perpendicular*uWidth/uViewport;
 bool endPoint=gl_VertexID>=2;float side=(gl_VertexID%2==0)?-1.0:1.0;
 vec2 pos=(endPoint?bp:ap)+side*offset;
 float z=-0.48*(endPoint?b.z:a.z);
 gl_Position=vec4(pos,z,1.0);vColor=aColor;
}`;
const edgeFS=`#version 300 es
precision highp float;
in vec3 vColor;out vec4 fragColor;
void main(){fragColor=vec4(vColor,1.0);}`;
function compile(type,src){const s=gl.createShader(type);gl.shaderSource(s,src);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;}
function program(vs,fs){const p=gl.createProgram();const v=compile(gl.VERTEX_SHADER,vs),f=compile(gl.FRAGMENT_SHADER,fs);gl.attachShader(p,v);gl.attachShader(p,f);gl.linkProgram(p);gl.deleteShader(v);gl.deleteShader(f);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));return {p,R:gl.getUniformLocation(p,'uRotation'),S:gl.getUniformLocation(p,'uScale'),viewport:gl.getUniformLocation(p,'uViewport'),width:gl.getUniformLocation(p,'uWidth')};}
function unpack(str){const b=atob(str);const bytes=new Uint8Array(b.length);for(let i=0;i<b.length;i++)bytes[i]=b.charCodeAt(i);return new Float32Array(bytes.buffer);}
function upload(data,instanced){const vao=gl.createVertexArray();gl.bindVertexArray(vao);const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);for(let i=0;i<3;i++){gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,3,gl.FLOAT,false,36,i*12);if(instanced)gl.vertexAttribDivisor(i,1);}gl.bindVertexArray(null);return {vao,b,count:data.length/9};}
function multiply(a,b){return [a[3]*b[0]+a[0]*b[3]+a[1]*b[2]-a[2]*b[1],a[3]*b[1]-a[0]*b[2]+a[1]*b[3]+a[2]*b[0],a[3]*b[2]+a[0]*b[1]-a[1]*b[0]+a[2]*b[3],a[3]*b[3]-a[0]*b[0]-a[1]*b[1]-a[2]*b[2]];}
function axis(x,y,z,a){const l=Math.hypot(x,y,z);if(!l)return [0,0,0,1];const s=Math.sin(a/2)/l;return [x*s,y*s,z*s,Math.cos(a/2)];}
const rad=Math.PI/180;
const initial=multiply(axis(0,0,1,cfg.roll*rad),multiply(axis(1,0,0,cfg.elevation*rad),axis(0,1,0,cfg.azimuth*rad)));
function matrix(q){const [x,y,z,w]=q;return new Float32Array([1-2*(y*y+z*z),2*(x*y+w*z),2*(x*z-w*y),2*(x*y-w*z),1-2*(x*x+z*z),2*(y*z+w*x),2*(x*z+w*y),2*(y*z-w*x),1-2*(x*x+y*y)]);}
function turn(t,dx,dy){const q=multiply(axis(dy,dx,0,Math.hypot(dx,dy)*0.012),t.q);const n=Math.hypot(...q);t.q=q.map(x=>x/n);schedule(t);}
let fp,ep;
try{fp=program(faceVS,faceFS);ep=program(edgeVS,edgeFS);for(const t of tiles){t.face=upload(unpack(t.m.faces),false);t.edge=upload(unpack(t.m.edges),true);t.q=initial.slice();}}
catch(e){fail('GPU initialization failed: '+e.message);return;}
const dirty=new Set();let frame=0;
function schedule(t){dirty.add(t);if(!frame)frame=requestAnimationFrame(flush);}
function flush(){frame=0;for(const t of dirty)draw(t);dirty.clear();}
function draw(t){
 const c=t.canvas;const r=c.getBoundingClientRect();if(!r.width||!r.height)return;
 const dpr=Math.min(window.devicePixelRatio||1,3);const w=Math.max(1,Math.round(r.width*dpr)),h=Math.max(1,Math.round(r.height*dpr));
 if(c.width!==w||c.height!==h){c.width=w;c.height=h;}if(work.width!==w||work.height!==h){work.width=w;work.height=h;}
 gl.viewport(0,0,w,h);gl.clearColor(249/255,251/255,252/255,1);gl.clearDepth(1);gl.depthMask(true);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);gl.disable(gl.BLEND);gl.disable(gl.CULL_FACE);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
 const R=matrix(t.q),s=0.88*Math.min(w,h),sx=s/w,sy=s/h;
 gl.useProgram(fp.p);gl.uniformMatrix3fv(fp.R,false,R);gl.uniform2f(fp.S,sx,sy);
 // Tiny face offset resolves coplanar edge/face depth ties. Back-facing
 // triangles remain enabled: nonconvex and hemi-polyhedra need both sides.
 gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(1,1);gl.bindVertexArray(t.face.vao);gl.drawArrays(gl.TRIANGLES,0,t.face.count);gl.disable(gl.POLYGON_OFFSET_FILL);
 gl.useProgram(ep.p);gl.uniformMatrix3fv(ep.R,false,R);gl.uniform2f(ep.S,sx,sy);gl.uniform2f(ep.viewport,w,h);gl.uniform1f(ep.width,cfg.edgeWidth*dpr);
 gl.bindVertexArray(t.edge.vao);gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,4,t.edge.count);gl.bindVertexArray(null);
 t.ctx.drawImage(work,0,0);t.draws=(t.draws||0)+1;
}
for(const t of tiles){const c=t.canvas;let p=null;
 c.addEventListener('pointerdown',e=>{if(p||e.button!==0)return;p={id:e.pointerId,x:e.clientX,y:e.clientY};c.setPointerCapture(e.pointerId);c.classList.add('dragging');e.preventDefault();});
 c.addEventListener('pointermove',e=>{if(!p||e.pointerId!==p.id)return;const dx=e.clientX-p.x,dy=e.clientY-p.y;p.x=e.clientX;p.y=e.clientY;turn(t,dx,dy);});
 const end=e=>{if(p&&p.id===e.pointerId){p=null;c.classList.remove('dragging');}};
 c.addEventListener('pointerup',end);c.addEventListener('pointercancel',end);c.addEventListener('lostpointercapture',end);
 c.addEventListener('dblclick',()=>{t.q=initial.slice();schedule(t);});
 c.addEventListener('keydown',e=>{const d={ArrowLeft:[-12,0],ArrowRight:[12,0],ArrowUp:[0,-12],ArrowDown:[0,12]}[e.key];if(d){e.preventDefault();turn(t,...d);}else if(e.key==='Home'){e.preventDefault();t.q=initial.slice();schedule(t);}});
}
const tileByCanvas=new Map(tiles.map(t=>[t.canvas,t]));
const observer=new ResizeObserver(entries=>{for(const e of entries){const t=tileByCanvas.get(e.target);if(t)schedule(t);}});for(const t of tiles){observer.observe(t.canvas);schedule(t);}
// A small diagnostic surface, useful for verifying rendering and GPU errors.
window.atlasDiagnostics=()=>({models:tiles.length,draws:tiles.map(t=>t.draws||0),triangles:tiles.map(t=>t.face.count/3),edges:tiles.map(t=>t.edge.count),gpuError:gl.getError(),depthBits:gl.getParameter(gl.DEPTH_BITS)});
})();
</script></body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("uniform_polyhedra_webgl_optimized.html"),
    )
    ap.add_argument("--azimuth", type=float, default=26.0)
    ap.add_argument("--elevation", type=float, default=19.0)
    ap.add_argument("--roll", type=float, default=8.0)
    ap.add_argument("--edge-width", type=float, default=1.45)
    ap.add_argument("--tol", type=float, default=2e-6)
    ap.add_argument("--rotations-only", action="store_true")
    ap.add_argument("--fill-rule", choices=["nonzero", "evenodd"], default="nonzero")
    args = ap.parse_args()
    if not all(
        math.isfinite(x)
        for x in (args.azimuth, args.elevation, args.roll, args.edge_width, args.tol)
    ):
        ap.error("Rendering parameters must be finite")
    if args.edge_width <= 0 or args.tol <= 0:
        ap.error("Edge width and tolerance must be positive")
    models = []
    for i, _ in enumerate(CATALOG, start=1):
        m = gpu_mesh(i, args)
        models.append(m)
        print(
            f'{m["id"]} {m["symbol"]}: V/E/F={m["nv"]}/{m["ne"]}/{m["nf"]}; {m["triangleCount"]} triangles',
            flush=True,
        )
    config = dict(
        azimuth=args.azimuth,
        elevation=args.elevation,
        roll=args.roll,
        edgeWidth=args.edge_width,
    )
    html = HTML.replace(
        "__MODELS__", json.dumps(models, separators=(",", ":"))
    ).replace("__CONFIG__", json.dumps(config))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html, encoding="utf-8")
    print(f"Wrote {args.output} ({args.output.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
