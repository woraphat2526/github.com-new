วิธีรัน (ต้องติดตั้ง Python 3.9+ และ ffmpeg)

1) ติดตั้ง ffmpeg
   Windows: winget install ffmpeg      macOS: brew install ffmpeg
   Ubuntu/Debian: sudo apt install ffmpeg
2) pip install -r requirements.txt
3) uvicorn server:app --host 0.0.0.0 --port 8000
4) เปิด http://localhost:8000

อัปเดต yt-dlp เป็นระยะ: pip install -U yt-dlp
