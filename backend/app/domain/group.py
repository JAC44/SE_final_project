from dataclasses import dataclass


@dataclass
class Group:
    code: str

    def matches(self, text: str) -> bool:
        """去除前後空白、不分大小寫比對（FR-007）。"""
        return text.strip().casefold() == self.code.casefold()


@dataclass(frozen=True)
class GroupSummary:
    code: str
    member_count: int
