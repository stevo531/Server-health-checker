import os
import json
import time
import requests
import smtplib

from email.message import EmailMessage
from concurrent.futures import ThreadPoolExecutor


def load_servers():
    env_servers = os.getenv("SERVERS")

    if env_servers:
        servers = [
            url.strip()
            for url in env_servers.split(",")
            if url.strip()
        ]

        print(f"Loaded {len(servers)} servers from environment")
        return servers

    try:
        with open("config.json", "r") as file:
            data = json.load(file)

        servers = data.get("servers", [])

        print(f"Loaded {len(servers)} servers from config file")
        return servers

    except FileNotFoundError:
        raise Exception(
            "No SERVERS environment variable "
            "or config.json file found."
        )

def check_server(url, retries=2):
    for attempt in range(retries + 1):

        try:
            start_time = time.perf_counter()

            response = requests.get(
                url,
                timeout=5
            )

            response_time = (
                time.perf_counter() - start_time
            ) * 1000

            healthy = (
                200 <= response.status_code < 300
            )

            slow = response_time > 500

            json_ok = None

            try:
                body = response.json()

                if isinstance(body, dict):
                    json_ok = (
                        body.get("status") == "ok"
                    )

            except Exception:
                pass

            return {
                "url": url,
                "status_code": response.status_code,
                "response_time": round(response_time),
                "healthy": healthy,
                "slow": slow,
                "json_ok": json_ok,
                "status": "OK" if healthy else "DOWN"
            }

        except requests.RequestException:

            if attempt == retries:

                return {
                    "url": url,
                    "status": "TIMEOUT",
                    "healthy": False,
                    "status_code": None,
                    "response_time": None,
                    "slow": False,
                    "json_ok": None
                }


def check_all_servers():
    servers = load_servers()

    with ThreadPoolExecutor(max_workers=10) as executor:
        results = list(
            executor.map(
                check_server,
                servers
            )
        )

    return results


def format_result(result):

    if result["status"] == "TIMEOUT":
        return f'{result["url"]} — TIMEOUT'

    line = (
        f'{result["url"]} '
        f'— {result["status"]} '
        f'({result["status_code"]}) '
        f'— {result["response_time"]}ms'
    )

    if result["slow"]:
        line += " [slow]"

    if result["json_ok"] is True:
        line += " [json ok]"

    return line

def send_alert(failed_services):

    if not failed_services:
        return

    sender = os.getenv("ALERT_EMAIL")
    password = os.getenv("ALERT_PASSWORD")
    recipient = os.getenv("ALERT_RECIPIENT")

    if not sender or not password or not recipient:
        print(
            "\nEmail alert skipped "
            "(missing email environment variables)"
        )
        return

    try:
        msg = EmailMessage()

        msg["Subject"] = "Server Health Alert"
        msg["From"] = sender
        msg["To"] = recipient

        msg.set_content(
            "Failed services:\n\n"
            + "\n".join(failed_services)
        )

        with smtplib.SMTP(
                "smtp.gmail.com",
                587
        ) as smtp:

            smtp.starttls()

            smtp.login(
                sender,
                password
            )

            smtp.send_message(msg)

        print("\nAlert email sent.")

    except Exception as e:
        print(f"\nFailed to send email: {e}")

def main():

    results = check_all_servers()

    failed_services = []

    print("SERVER HEALTH REPORT: ")

    for result in results:

        print(
            format_result(result)
        )

        if not result["healthy"]:
            failed_services.append(
                result["url"]
            )

    print("\n===============================\n")

    if failed_services:

        print(
            "Failed services:"
        )

        for service in failed_services:
            print(
                f"- {service}"
            )

    else:
        print(
            "Failed services: None"
        )

    send_alert(
        failed_services
    )


if __name__ == "__main__":
    main()