"""Demo khóa dòng: gửi 2 khoản chi cùng lúc vào một ví chỉ đủ tiền cho 1 khoản.

Kết quả đúng ở mọi vòng: một yêu cầu 201, một yêu cầu 400 (insufficient_balance),
số dư cuối 500.000 đ và không bao giờ âm.

Cần server đang chạy trên PostgreSQL. SQLite không hỗ trợ SELECT ... FOR UPDATE
nên không dùng để chứng minh khóa dòng.

    python scripts/demo_concurrency.py [--base-url http://127.0.0.1:8000] [--rounds 5]
"""
import argparse
import json
import sys
import threading
import urllib.error
import urllib.request

EMAIL, PASSWORD = "24520001@gm.uit.edu.vn", "Student@123"


def call(base_url, method, path, token=None, body=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        f"{base_url}/api/v1{path}",
        method=method,
        headers=headers,
        data=json.dumps(body).encode() if body is not None else None,
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, {}


def run_round(base_url, token):
    """Trả về (danh sách mã HTTP đã sắp xếp, số dư cuối)."""
    _, wallet = call(base_url, "POST", "/wallets/", token, {
        "name": "Ví thử khóa dòng", "wallet_type": "OTHER", "balance": "1500000.00",
    })
    wallet_id = wallet["data"]["id"]
    statuses, barrier = [], threading.Barrier(2)

    def spend():
        barrier.wait()  # Hai luồng cùng xuất phát.
        status, _ = call(base_url, "POST", "/transactions/", token, {
            "wallet": wallet_id, "transaction_type": "EXPENSE",
            "amount": "1000000.00", "note": "Thử chi đồng thời",
        })
        statuses.append(status)

    threads = [threading.Thread(target=spend) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    _, after = call(base_url, "GET", f"/wallets/{wallet_id}/", token)
    balance = float(after["data"]["balance"])

    # Dọn dữ liệu thử để không làm lệch số liệu phân tích khi demo tiếp.
    _, listed = call(base_url, "GET", f"/transactions/?wallet_id={wallet_id}", token)
    data = listed.get("data", [])
    for item in data if isinstance(data, list) else data.get("results", []):
        if item["wallet"] == wallet_id:
            call(base_url, "DELETE", f"/transactions/{item['id']}/", token)
    call(base_url, "DELETE", f"/wallets/{wallet_id}/", token)
    return sorted(statuses), balance


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()

    status, body = call(args.base_url, "POST", "/auth/login/", body={
        "email": EMAIL, "password": PASSWORD,
    })
    if status != 200:
        sys.exit(f"Không đăng nhập được (HTTP {status}). Đã chạy seed_data chưa?")

    print("Ví 1.500.000 đ, hai khoản chi 1.000.000 đ gửi cùng lúc:")
    failed = 0
    for index in range(1, args.rounds + 1):
        statuses, balance = run_round(args.base_url, body["access"])
        ok = statuses == [201, 400] and balance == 500_000
        failed += not ok
        print(f"  Vòng {index}: HTTP {statuses}, số dư cuối {balance:,.0f} đ -> {'ĐÚNG' if ok else 'SAI'}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
