from __future__ import annotations

import argparse
import os
import time
from pathlib import Path

import httpx

DATASETS = [
    ("product", "01-产品基础信息.xlsx"),
    ("inventory_snapshot", "02-库存快照.xlsx"),
    ("outbound", "03-每日出库流水.xlsx"),
    ("in_transit", "04-在途库存.xlsx"),
    ("annual_gmv_target", "05-年度GMV目标.xlsx"),
]


def wait_batch(client: httpx.Client, headers: dict[str, str], batch_id: str) -> dict:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        detail = client.get(f"/uploads/{batch_id}", headers=headers).raise_for_status().json()
        if detail["status"] not in {"pending", "processing"}:
            return detail
        time.sleep(0.25)
    raise TimeoutError(f"upload batch timed out: {batch_id}")


def upload(client: httpx.Client, headers: dict[str, str], dataset: str, path: Path) -> dict:
    with path.open("rb") as handle:
        response = client.post("/uploads", headers=headers, data={"dataset_type": dataset}, files={"file": (path.name, handle, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    response.raise_for_status()
    return wait_batch(client, headers, response.json()["id"])


def main() -> None:
    parser = argparse.ArgumentParser(description="真实Excel全链路烟测")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000/api/v1")
    parser.add_argument("--username", default=os.getenv("ADMIN_USERNAME", "admin"))
    parser.add_argument("--password", default=os.getenv("ADMIN_PASSWORD"))
    parser.add_argument("--sample-dir", type=Path, default=Path("sample_data"))
    args = parser.parse_args()
    if not args.password:
        raise SystemExit("请通过 ADMIN_PASSWORD 或 --password 提供烟测账号密码")

    with httpx.Client(base_url=args.base_url, timeout=30) as client:
        login = client.post("/auth/login", data={"username": args.username, "password": args.password}).raise_for_status().json()
        headers = {"Authorization": f"Bearer {login['access_token']}"}
        for dataset, filename in DATASETS:
            detail = upload(client, headers, dataset, args.sample_dir / filename)
            assert detail["failed_rows"] == 0, detail
            assert detail["success_rows"] > 0, detail
            print(f"upload {dataset}: {detail['success_rows']} rows")

        duplicate = upload(client, headers, "product", args.sample_dir / "01-产品基础信息.xlsx")
        assert duplicate["duplicate_rows"] == duplicate["total_rows"]
        print(f"duplicate detection: {duplicate['duplicate_rows']} rows")

        dashboard = client.get("/dashboard/overview", headers=headers).raise_for_status().json()
        assert dashboard["metrics"]["inventory_value"]["value"] is not None
        assert dashboard["metrics"]["penetration_rate"]["value"] is not None
        print("dashboard calculations: ok")

        replenishment = client.get("/analytics/replenishment", headers=headers).raise_for_status().json()
        assert replenishment["items"]
        reorder = client.post("/analytics/reorder", headers=headers, json={}).raise_for_status().json()
        assert reorder["items"]
        print("replenishment and reorder: ok")

        inventory = client.get("/maintenance/inventory", headers=headers).raise_for_status().json()["items"][0]
        client.patch(f"/maintenance/inventory/{inventory['id']}", headers=headers, json={"on_hand_qty": inventory["on_hand_qty"], "reason": "自动化验收审计"}).raise_for_status()
        audits = client.get("/audit-logs", headers=headers).raise_for_status().json()
        assert any(item["reason"] == "自动化验收审计" for item in audits["items"])
        print("maintenance audit: ok")

        job = client.post("/exports", headers=headers, json={"export_type": "replenishment", "filters": {}}).raise_for_status().json()
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            jobs = client.get("/exports", headers=headers).raise_for_status().json()["items"]
            current = next(item for item in jobs if item["id"] == job["id"])
            if current["status"] == "completed":
                result = client.get(f"/exports/{job['id']}/download", headers=headers).raise_for_status()
                assert result.content.startswith(b"PK")
                break
            if current["status"] == "failed":
                raise AssertionError(current)
            time.sleep(0.25)
        else:
            raise TimeoutError("export job timed out")
        print("background export: ok")

        rollback = client.post(f"/uploads/{duplicate['id']}/rollback", headers=headers, data={"reason": "自动化验收回滚"})
        rollback.raise_for_status()
        assert rollback.json()["status"] == "rolled_back"
        print("batch rollback: ok")

    print("SMOKE TEST PASSED")


if __name__ == "__main__":
    main()
