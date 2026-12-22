from decimal import Decimal
import pytest
from pydantic import ValidationError

from app.modules.pagos_docentes.schemas import PaymentReady


def test_payment_ready_preserves_exact_decimal_amount() -> None:
    payment = PaymentReady.model_validate({"monto": "0.10"})

    assert payment.monto == Decimal("0.10")
    assert str(payment.monto) == "0.10"


@pytest.mark.parametrize("amount", ["0", "-0.01", "1.001", "10000000000.00"])
def test_payment_ready_rejects_invalid_decimal_boundaries(amount: str) -> None:
    with pytest.raises(ValidationError):
        PaymentReady.model_validate({"monto": amount})


async def test_ready_endpoint_requires_authentication(client) -> None:
    response = await client.post(
        "/api/v1/finance/payments/1/ready",
        json={"monto": "1250.10"},
    )

    assert response.status_code == 401
