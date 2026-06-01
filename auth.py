from kiteconnect import KiteConnect
import webbrowser, os
from dotenv import load_dotenv

load_dotenv()
kite = KiteConnect(api_key=os.getenv("KITE_API_KEY"))

def login():
    url = kite.login_url()
    print(f"Opening: {url}")
    webbrowser.open(url)
    request_token = input("Paste request_token from redirect URL: ").strip()
    session = kite.generate_session(request_token, api_secret=os.getenv("KITE_API_SECRET"))
    with open(".access_token", "w") as f:
        f.write(session["access_token"])
    print("Logged in successfully.")

def get_kite():
    with open(".access_token") as f:
        kite.set_access_token(f.read().strip())
    return kite

if __name__ == "__main__":
    login()