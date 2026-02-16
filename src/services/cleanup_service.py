import os
import shutil
import threading
import time

import schedule
PROCESSED_DIR = os.path.join(os.getcwd(), "Processed_pdfs")

def cleanup_processed():
    """Deletes all files from Processed_pdfs folder"""
    print("|INFO   | Starting daily cleanup of Processed_pdfs...")
    for file in os.listdir(PROCESSED_DIR):
        file_path = os.path.join(PROCESSED_DIR, file)
        try:
            if os.path.isfile(file_path) or os.path.islink(file_path):
                os.remove(file_path)
            elif os.path.isdir(file_path):
                shutil.rmtree(file_path)
            print(f"|INFO   | Deleted: {file_path}")
        except Exception as e:
            print(f"|ERROR  | Failed to delete {file_path}: {e}")
    print("|INFO   | Cleanup completed.")

def start_cleanup_scheduler():
    """Runs the cleanup job daily at 4 PM in background"""
    schedule.every().saturday.at("16:00").do(cleanup_processed)  # 4 PM IST

    def run_schedule():
        while True:
            schedule.run_pending()
            time.sleep(30)

    # Run scheduler in background thread
    t = threading.Thread(target=run_schedule, daemon=True)
    t.start()
