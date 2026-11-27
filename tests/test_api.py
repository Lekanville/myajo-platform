import json
import urllib.error
import urllib.parse
import urllib.request
import uuid
import sys
from decimal import Decimal

BASE_URL = "http://localhost:8000"


def make_request(path, method="GET", data=None, headers=None):
    url = f"{BASE_URL}{path}"
    req_headers = {"Accept": "application/json"}
    if headers:
        req_headers.update(headers)

    body = None
    if data is not None:
        if isinstance(data, dict) and req_headers.get("Content-Type") == "application/x-www-form-urlencoded":
            body = urllib.parse.urlencode(data).encode("utf-8")
        else:
            req_headers["Content-Type"] = "application/json"
            body = json.dumps(data).encode("utf-8")

    req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            content = resp.read().decode("utf-8")
            status_code = resp.status
            return status_code, json.loads(content) if content else None
    except urllib.error.HTTPError as exc:
        content = exc.read().decode("utf-8")
        try:
            parsed = json.loads(content)
        except Exception:
            parsed = content
        return exc.code, parsed


def run_api_tests():
    print("=" * 60)
    print("RUNNING CORE ROSCA API ENDPOINT TESTS")
    print("=" * 60)
    uid = uuid.uuid4().hex[:8]

    # 1. Register User 1
    print("\n1. Testing User Registration (POST /api/v1/auth/register)...")
    user1_payload = {
        "email": f"test_alice_{uid}@example.com",
        "username": f"alice_{uid}",
        "password": "Password123!",
        "first_name": "Alice",
        "last_name": "Ade",
        "other_names": "Bolu",
        "is_active": True,
    }
    status, user1 = make_request("/api/v1/auth/register", method="POST", data=user1_payload)
    assert status == 201, f"Expected 201, got {status}: {user1}"
    assert user1["email"] == user1_payload["email"]
    assert user1["first_name"] == "Alice"
    assert "hashed_password" not in user1
    print(f"✓ Registered Alice (ID: {user1['id']})")

    # 2. Duplicate Registration Conflict
    print("\n2. Testing Duplicate User Registration (409 Conflict)...")
    status, err = make_request("/api/v1/auth/register", method="POST", data=user1_payload)
    assert status == 409, f"Expected 409 Conflict, got {status}: {err}"
    print(f"✓ Correctly returned 409 Conflict: {err['detail']}")

    # 3. User Login
    print("\n3. Testing User Login (POST /api/v1/auth/login)...")
    status, token_resp = make_request(
        "/api/v1/auth/login",
        method="POST",
        data={"username": user1_payload["username"], "password": "Password123!"},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert status == 200, f"Expected 200, got {status}: {token_resp}"
    token1 = token_resp["access_token"]
    assert token_resp["token_type"] == "bearer"
    auth_headers1 = {"Authorization": f"Bearer {token1}"}
    print("✓ Successfully logged in and received JWT")

    # 4. User Profile via Bearer Auth
    print("\n4. Testing Current User Profile (GET /api/v1/auth/me)...")
    status, me = make_request("/api/v1/auth/me", headers=auth_headers1)
    assert status == 200, f"Expected 200, got {status}: {me}"
    assert me["id"] == user1["id"]
    print("✓ Verified authenticated user profile")

    # 5. Create Group (Atomically assigns creator as ADMIN in payout_order 1)
    print("\n5. Testing Group Creation (POST /api/v1/groups)...")
    group_payload = {
        "name": f"Lagos Wealth Circle {uid}",
        "description": "Weekly ajo savings for entrepreneurs",
        "total_slots": 3,
        "contribution_amount": "50000.00",
        "cycle_frequency": "weekly",
        "start_date": "2026-12-01T00:00:00Z",
    }
    status, group = make_request("/api/v1/groups", method="POST", data=group_payload, headers=auth_headers1)
    assert status == 201, f"Expected 201, got {status}: {group}"
    group_id = group["id"]
    assert group["creator_id"] == user1["id"]
    assert group["contribution_amount"] == "50000.00"
    assert len(group["members"]) == 1
    admin_member = group["members"][0]
    assert admin_member["user_id"] == user1["id"]
    assert admin_member["role"] == "admin"
    assert admin_member["payout_order"] == 1
    print(f"✓ Group created: {group['name']} (ID: {group_id})")
    print(f"✓ Creator automatically assigned as ADMIN in slot {admin_member['payout_order']}")

    # 6. List Groups & Get Group by ID
    print("\n6. Testing Group Retrieval (GET /groups, GET /groups/{id})...")
    status, group_list = make_request("/api/v1/groups")
    assert status == 200, f"Expected 200, got {status}: {group_list}"
    assert any(g["id"] == group_id for g in group_list)

    status, fetched_group = make_request(f"/api/v1/groups/{group_id}")
    assert status == 200, f"Expected 200, got {status}: {fetched_group}"
    assert len(fetched_group["members"]) == 1
    print("✓ Successfully retrieved group with eager-loaded members")

    # 7. Creator attempting to re-join the same group (409 Conflict)
    print("\n7. Testing Creator re-joining own group (409 Conflict)...")
    status, err = make_request(f"/api/v1/groups/{group_id}/join", method="POST", headers=auth_headers1)
    assert status == 409, f"Expected 409 Conflict, got {status}: {err}"
    print(f"✓ Correctly prevented duplicate membership: {err['detail']}")

    # 8. Register and Login User 2 (Bob)
    print("\n8. Registering & Authenticating User 2 (Bob)...")
    user2_payload = {
        "email": f"test_bob_{uid}@example.com",
        "username": f"bob_{uid}",
        "password": "Password123!",
        "first_name": "Bob",
        "last_name": "Okafor",
        "is_active": True,
    }
    status, user2 = make_request("/api/v1/auth/register", method="POST", data=user2_payload)
    assert status == 201
    status, token_resp2 = make_request(
        "/api/v1/auth/login",
        method="POST",
        data={"username": user2_payload["username"], "password": "Password123!"},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert status == 200
    auth_headers2 = {"Authorization": f"Bearer {token_resp2['access_token']}"}
    print(f"✓ Registered & Authenticated Bob (ID: {user2['id']})")

    # 9. User 2 Joins Group (auto-assign slot -> should get slot 2)
    print("\n9. User 2 Joins Group without specifying slot (auto-assigned slot)...")
    status, member2 = make_request(f"/api/v1/groups/{group_id}/join", method="POST", headers=auth_headers2)
    assert status == 201, f"Expected 201, got {status}: {member2}"
    assert member2["payout_order"] == 2
    assert member2["role"] == "member"
    print(f"✓ Bob auto-assigned slot {member2['payout_order']}")

    # 10. Register and Login User 3 (Charlie)
    print("\n10. Registering & Authenticating User 3 (Charlie)...")
    user3_payload = {
        "email": f"test_charlie_{uid}@example.com",
        "username": f"charlie_{uid}",
        "password": "Password123!",
        "first_name": "Charlie",
        "last_name": "Eze",
        "is_active": True,
    }
    status, user3 = make_request("/api/v1/auth/register", method="POST", data=user3_payload)
    assert status == 201
    status, token_resp3 = make_request(
        "/api/v1/auth/login",
        method="POST",
        data={"username": user3_payload["username"], "password": "Password123!"},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert status == 200
    auth_headers3 = {"Authorization": f"Bearer {token_resp3['access_token']}"}
    print(f"✓ Registered & Authenticated Charlie (ID: {user3['id']})")

    # 11. User 3 tries to join with slot 2 (already taken by Bob) -> 409 Conflict
    print("\n11. User 3 requests already-taken slot 2 (409 Conflict)...")
    status, err = make_request(
        f"/api/v1/groups/{group_id}/join",
        method="POST",
        data={"payout_order": 2},
        headers=auth_headers3,
    )
    assert status == 409, f"Expected 409 Conflict, got {status}: {err}"
    print(f"✓ Correctly returned 409 Conflict: {err['detail']}")

    # 12. User 3 joins requesting slot 3 (available)
    print("\n12. User 3 requests slot 3 (valid available slot)...")
    status, member3 = make_request(
        f"/api/v1/groups/{group_id}/join",
        method="POST",
        data={"payout_order": 3},
        headers=auth_headers3,
    )
    assert status == 201, f"Expected 201, got {status}: {member3}"
    assert member3["payout_order"] == 3
    print("✓ Charlie successfully assigned requested slot 3")

    # 13. Group is now full (3/3 slots). Register User 4 and try to join full group -> 400 Bad Request
    print("\n13. Register User 4 and test joining full group (400 Bad Request)...")
    user4_payload = {
        "email": f"test_david_{uid}@example.com",
        "username": f"david_{uid}",
        "password": "Password123!",
        "first_name": "David",
        "last_name": "Bello",
        "is_active": True,
    }
    status, user4 = make_request("/api/v1/auth/register", method="POST", data=user4_payload)
    assert status == 201
    status, token_resp4 = make_request(
        "/api/v1/auth/login",
        method="POST",
        data={"username": user4_payload["username"], "password": "Password123!"},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    auth_headers4 = {"Authorization": f"Bearer {token_resp4['access_token']}"}

    status, err = make_request(f"/api/v1/groups/{group_id}/join", method="POST", headers=auth_headers4)
    assert status == 400, f"Expected 400 Bad Request, got {status}: {err}"
    print(f"✓ Correctly returned 400 Bad Request when full: {err['detail']}")

    print("\n" + "=" * 60)
    print("ALL API ENDPOINT TESTS PASSED SUCCESSFULLY! 🎉")
    print("=" * 60)


if __name__ == "__main__":
    run_api_tests()
