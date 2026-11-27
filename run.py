import uvicorn
import os
from dotenv import load_dotenv

load_dotenv()

# Get port from environment or use default (last 4 digits of student ID)
# Replace 9090 with your actual student ID's last 4 digits
PORT = int(os.getenv("PORT", "9090"))

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=PORT,
        reload=True  # Set to False in production
    )

