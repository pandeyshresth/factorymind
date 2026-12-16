"""Live sensor stream simulator (demo ke liye). Data SIMULATED hai — dashboard pe yahi likha hai.

Har N seconds me har machine ki ek reading API ko bhejta hai. Ek machine ko dheere dheere
"kharab" karta hai (tool wear + torque badhte hain) taaki live demo me risk badhe aur alert aaye.

    python scripts/simulate_sensors.py --api http://localhost:8000 --degrade CNC-03 --interval 3
"""
import argparse
import random
import time

import httpx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--email", default="supervisor@factorymind.local")
    ap.add_argument("--password", default="Super@12345")
    ap.add_argument("--degrade", default="CNC-03", help="machine name that slowly fails")
    ap.add_argument("--interval", type=float, default=3.0)
    ap.add_argument("--steps", type=int, default=200)
    a = ap.parse_args()

    c = httpx.Client(base_url=a.api, timeout=30)
    tok = c.post("/auth/login", data={"username": a.email, "password": a.password}).json()["access_token"]
    c.headers["Authorization"] = f"Bearer {tok}"
    machines = c.get("/machines").json()
    wear = {m["id"]: random.randint(5, 60) for m in machines}

    for step in range(a.steps):
        readings = []
        for m in machines:
            bad = m["name"] == a.degrade
            wear[m["id"]] = min(250, wear[m["id"]] + (3 if bad else 1))
            air = 300 + random.gauss(0, 1.5)
            rpm = max(1300, random.gauss(1540, 70)) - (min(step, 60) * 2 if bad else 0)
            torque = max(5, 40 * 1540 / rpm + random.gauss(0, 3)) + (min(step, 60) * 0.25 if bad else 0)
            readings.append({"machine_id": m["id"], "product_type": "L" if "CNC" in m["name"] else "M",
                             "air_temp": round(air, 1), "process_temp": round(air + 10 + random.gauss(0, 0.8), 1),
                             "rpm": round(rpm), "torque": round(torque, 1), "tool_wear": wear[m["id"]]})
        r = c.post("/sensors/ingest", json={"readings": readings}).json()
        risky = {m["name"]: p["risk"] for m, p in zip(machines, r.get("predictions", [])) if p["risk"] > 0.3}
        print(f"step {step:3d}  stored={r['stored']}  risky={risky}  alerts={[x['message'][:60] for x in r['alerts']]}")
        time.sleep(a.interval)


if __name__ == "__main__":
    main()
