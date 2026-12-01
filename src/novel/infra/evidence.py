"""Exact arithmetic evidence validation migrated from bootstrap-spatial."""
from datetime import datetime
from decimal import Decimal, DecimalException
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Calculation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["short_pnl", "long_pnl", "difference", "elapsed_ms"]
    inputs: list[str]
    result: str

    def verify(self) -> None:
        try:
            if self.kind == "elapsed_ms":
                start, end = map(datetime.fromisoformat, self.inputs)
                delta = end - start
                expected = (Decimal(delta.days * 86400000 + delta.seconds * 1000)
                            + Decimal(delta.microseconds) / 1000)
            elif self.kind == "difference":
                first, second = map(Decimal, self.inputs)
                expected = first - second
            else:
                entry, exit_price, quantity, multiplier = map(Decimal, self.inputs)
                expected = (entry - exit_price) * quantity * multiplier
                if self.kind == "long_pnl":
                    expected = -expected
            actual = Decimal(self.result)
            if not expected.is_finite() or not actual.is_finite() or expected != actual:
                raise ValueError("calculation mismatch")
        except (DecimalException, ValueError, TypeError, OverflowError) as error:
            raise ValueError(f"Invalid {self.kind} calculation; use exact decimal inputs "
                             "or ISO timestamps for elapsed_ms") from error
