import json
import os
from typing import List, Optional

class SimpleMemory:
    """
    Memory implemented as a list of textual reflections, consistent with
    the original repository's simple 'memory' usage (list of strings).
    Methods provided to append/get recent and persist to disk (json).
    """
    def __init__(self, initial: Optional[List[str]] = None):
        self._memory = list(initial) if initial else []

    def append(self, reflection: str):
        self._memory.append(reflection)

    def get_recent(self, n: int = 3):
        return self._memory[-n:] if n > 0 else list(self._memory)

    def all(self):
        return list(self._memory)

    def save(self, path: str):
        data = {"memory": self._memory}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: str):
        if not os.path.exists(path):
            return cls()
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls(initial=data.get("memory", []))
