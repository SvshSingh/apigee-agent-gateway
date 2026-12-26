"""Orders API: REST for single resources, GraphQL for callers that need orders with their lines in one request."""
import strawberry
from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel
from strawberry.fastapi import GraphQLRouter

from services.auth import gateway_caller

app = FastAPI(title="Orders API", version="1.0.0", description="Warehouse orders. Contains customer contact details.")


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True}


class Customer(BaseModel):
    name: str
    email: str
    phone: str


class Line(BaseModel):
    sku: str
    quantity: int


class Order(BaseModel):
    id: str
    status: str
    robot_id: str
    customer: Customer
    lines: list[Line]


ORDERS = {
    f"o{i}": Order(id=f"o{i}", status="picking" if i % 2 else "packed", robot_id=f"r{i % 8 + 1}",
                   customer=Customer(name=f"Customer {i}", email=f"customer{i}@example.com",
                                     phone=f"+91 98000000{i:02d}"),
                   lines=[Line(sku=f"SKU-{i}{n}", quantity=n + 1) for n in range(2)])
    for i in range(1, 13)
}


@app.get("/orders", response_model=list[Order], operation_id="listOrders")
def list_orders(limit: int = Query(5, ge=1, le=50), after: str | None = None, _: dict = Depends(gateway_caller)):
    ids = list(ORDERS)
    start = ids.index(after) + 1 if after in ORDERS else 0
    return [ORDERS[i] for i in ids[start:start + limit]]


@app.get("/orders/{order_id}", response_model=Order, operation_id="getOrder")
def get_order(order_id: str, _: dict = Depends(gateway_caller)):
    if order_id not in ORDERS:
        raise HTTPException(404, "no such order")
    return ORDERS[order_id]


@strawberry.type
class LineType:
    sku: str
    quantity: int


@strawberry.type
class OrderType:
    """No customer contact fields: they are not reachable through GraphQL at all."""
    id: str
    status: str
    robot_id: str
    lines: list[LineType]


@strawberry.type
class Query_:
    @strawberry.field
    def orders(self, status: str | None = None) -> list[OrderType]:
        return [OrderType(id=o.id, status=o.status, robot_id=o.robot_id,
                          lines=[LineType(sku=x.sku, quantity=x.quantity) for x in o.lines])
                for o in ORDERS.values() if status in (None, o.status)]


app.include_router(GraphQLRouter(strawberry.Schema(query=Query_), graphql_ide=None), prefix="/graphql",
                   dependencies=[Depends(gateway_caller)], include_in_schema=False)
