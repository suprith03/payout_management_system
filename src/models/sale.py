"""Sale entity representation."""

from dataclasses import dataclass
from typing import Optional

from .enums import SaleStatus, ADVANCE_RATE


@dataclass
class Sale:
    """Affiliate sale record."""
    id: int
    user_id: str
    brand: str
    status: SaleStatus
    earning: float
    advance_paid: float = 0.0
    advance_paid_at: Optional[str] = None
    reconciled_at: Optional[str] = None

    @property
    def advance_eligible(self) -> bool:
        """Check advance eligibility."""
        return self.status == SaleStatus.PENDING and self.advance_paid == 0

    @property
    def advance_amount(self) -> float:
        """Compute 10% advance."""
        return round(self.earning * ADVANCE_RATE, 2)

    def final_adjustment(self, new_status: SaleStatus) -> float:
        """Compute reconciliation adjustment."""
        if new_status == SaleStatus.APPROVED:
            return round(self.earning - self.advance_paid, 2)
        if new_status == SaleStatus.REJECTED:
            return round(-self.advance_paid, 2)
        raise ValueError(f"Invalid reconciliation status: {new_status}")
