"""Start the Apigee emulator, deploy the proxies, load the products and apps.

    python -m tools.gateway start | deploy | stop
"""
import io
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
IMAGE = "gcr.io/apigee-release/hybrid/apigee-emulator:2.0.4"
NAME, ADMIN, ENV = "apigee-agent-gateway", "http://localhost:8080/v1/emulator", "test"


def zipped(folder: Path, prefix: str = "") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file():
                z.write(f, prefix + f.relative_to(folder).as_posix())
    return buf.getvalue()


def start():
    subprocess.run(["docker", "run", "-d", "--name", NAME, "--privileged", "-p", "8080:8080", "-p", "8998:8998",
                    "--add-host", "host.docker.internal:host-gateway", IMAGE], check=True)
    for _ in range(60):
        try:
            print(httpx.get(f"{ADMIN}/version", timeout=3).raise_for_status().text)
            return
        except httpx.HTTPError:
            time.sleep(2)
    raise SystemExit("the emulator did not start in 2 minutes")


def deploy():
    def post(path, data):
        r = httpx.post(f"{ADMIN}/{path}", content=data, headers={"Content-Type": "application/zip"}, timeout=120)
        print(path, r.status_code, r.text[:3000])
        r.raise_for_status()

    post(f"deploy?environment={ENV}", zipped(ROOT / "src/main", "src/main/"))
    post("setup/tests", zipped(ROOT / "src/tests" / ENV))
    print(httpx.get(f"{ADMIN}/tree").text)


def credentials(app: str) -> tuple[str, str]:
    """Key and secret that the emulator issued to an app."""
    apps = httpx.get(f"{ADMIN}/test/developerapps").raise_for_status().json()
    cred = next(a for a in apps if a["name"] == app)["credentials"][0]
    return cred["consumerKey"], cred["consumerSecret"]


def stop():
    subprocess.run(["docker", "rm", "-f", NAME], check=True)


if __name__ == "__main__":
    {"start": start, "deploy": deploy, "stop": stop}[sys.argv[1]]()
