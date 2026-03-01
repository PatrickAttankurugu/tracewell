from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models.customer import Customer
from backend.schemas.customer import CustomerCreate, CustomerResponse

router = APIRouter(prefix="/api/v1/customers", tags=["Customers"])


@router.post("/", response_model=CustomerResponse, status_code=201)
async def create_customer(customer_in: CustomerCreate, db: AsyncSession = Depends(get_db)):
    customer = Customer(
        name=customer_in.name,
        customer_type=customer_in.customer_type.value,
        jurisdiction=customer_in.jurisdiction,
        risk_rating=customer_in.risk_rating.value if customer_in.risk_rating else "unrated",
        kyc_data=customer_in.kyc_data,
    )
    db.add(customer)
    await db.commit()
    await db.refresh(customer)
    return customer


@router.get("/", response_model=list[CustomerResponse])
async def list_customers(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Customer).order_by(Customer.created_at.desc()).offset(skip).limit(limit)
    )
    return result.scalars().all()


@router.get("/{customer_id}", response_model=CustomerResponse)
async def get_customer(customer_id: UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Customer).where(Customer.id == customer_id))
    customer = result.scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer
