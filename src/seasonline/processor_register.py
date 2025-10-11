"""Processor register: contracts and transfer safeguards.

Every external processor holding player data needs a declared
contract and, for cross-border transfers, a declared safeguard;
the board names processors missing either, weighted by the
records they hold so exposure is visible in heads.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("ProcessorBoard", "ProcessorFact", "ProcessorLine",
           "processor_board")


class ProcessorFact(NamedTuple):
    """One declared external data processor."""

    processor_name: str
    processor_records: int
    processor_contract_declared: bool
    processor_cross_border: bool
    processor_safeguard_declared: bool


class ProcessorLine(NamedTuple):
    """Compliance verdict for one processor."""

    processor_line_name: str
    processor_line_records: int
    processor_line_verdict: str


class ProcessorBoard(NamedTuple):
    """All processors with exposed records counted."""

    processor_lines: tuple[ProcessorLine, ...]
    processor_exposed_records: int
    processor_noncompliant: int


def processor_board(processors: Sequence[ProcessorFact]) -> ProcessorBoard:
    """Contract and safeguard coverage per processor."""
    refuse_empty(processors, "processor_no_processors",
                 "no processors declared")
    lines: list[ProcessorLine] = []
    exposed = noncompliant = 0
    for processor in processors:
        refuse_negative("processor_count_negative",
                        f"processor {processor.processor_name!r}",
                        processor.processor_records)
        verdict = ("no_contract" if not processor.processor_contract_declared
                   else "transfer_without_safeguard"
                   if processor.processor_cross_border
                   and not processor.processor_safeguard_declared
                   else "compliant")
        if verdict != "compliant":
            noncompliant += 1
            exposed += processor.processor_records
        lines.append(ProcessorLine(processor.processor_name,
                                   processor.processor_records, verdict))
    lines.sort(key=lambda line: -line.processor_line_records)
    return ProcessorBoard(tuple(lines), exposed, noncompliant)
