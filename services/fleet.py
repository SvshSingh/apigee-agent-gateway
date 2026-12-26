"""Fleet API: robot status, and commands that change what a robot does."""
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel

from services.auth import gateway_caller

app = FastAPI(title="Fleet API", version="1.0.0", description="Status of warehouse robots, and commands to them.")


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True}


class Robot(BaseModel):
    id: str
    state: Literal["working", "charging", "idle", "stopped"]
    battery_pct: int


class Command(BaseModel):
    action: Literal["stop", "resume", "charge"]


class CommandResult(BaseModel):
    robot_id: str
    state: str
    requested_by: str


ROBOTS = {f"r{i}": Robot(id=f"r{i}", state="working" if i % 3 else "charging", battery_pct=100 - 9 * i)
          for i in range(1, 9)}
NEXT_STATE = {"stop": "stopped", "resume": "working", "charge": "charging"}


@app.get("/robots", response_model=list[Robot], operation_id="listRobots")
def list_robots(limit: int = Query(20, ge=1, le=100), _: dict = Depends(gateway_caller)):
    return list(ROBOTS.values())[:limit]


@app.get("/robots/{robot_id}", response_model=Robot, operation_id="getRobot")
def get_robot(robot_id: str, _: dict = Depends(gateway_caller)):
    if robot_id not in ROBOTS:
        raise HTTPException(404, "no such robot")
    return ROBOTS[robot_id]


@app.post("/robots/{robot_id}/commands", response_model=CommandResult, status_code=202, operation_id="commandRobot")
def command_robot(robot_id: str, command: Command, caller: dict = Depends(gateway_caller)):
    if robot_id not in ROBOTS:
        raise HTTPException(404, "no such robot")
    robot = ROBOTS[robot_id]
    ROBOTS[robot_id] = robot.model_copy(update={"state": NEXT_STATE[command.action]})
    return CommandResult(robot_id=robot_id, state=ROBOTS[robot_id].state, requested_by=caller["sub"])
