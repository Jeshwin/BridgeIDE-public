import hashlib

_PALETTE = [
    "#E06C75", "#61AFEF", "#98C379", "#C678DD", "#E5C07B",
    "#56B6C2", "#BE5046", "#D19A66", "#2BBB8A", "#FF6AC1",
    "#7C4DFF", "#FF9E64", "#F44747", "#4EC9B0", "#DCDCAA",
    "#CE9178", "#9CDCFE", "#C586C0", "#569CD6", "#B5CEA8",
    "#D7BA7D", "#85DDFF", "#F78C6C", "#FFCB6B", "#C792EA",
    "#82AAFF", "#FF5370", "#A9C77D", "#E2B93D", "#FC929E",
    "#00BCD4", "#FF7043",
]


def _deterministic_color(id: str) -> str:
    h = hashlib.sha256(id.encode()).hexdigest()
    return _PALETTE[int(h, 16) % len(_PALETTE)]
