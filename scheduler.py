import datetime
from apscheduler.schedulers.background import BackgroundScheduler
from crawler import fetch_all_cbnu_regulations
from rag_engine import update_vector_db

def weekly_update_job():
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{now}] 충북대 규정집 자동 점검 시작")
    changed = fetch_all_cbnu_regulations()
    if changed:
        update_vector_db(changed)
    return len(changed)

def start_scheduler():
    scheduler = BackgroundScheduler(timezone="Asia/Seoul")
    scheduler.add_job(weekly_update_job, "cron", day_of_week="mon", hour=9, minute=0)
    scheduler.start()
    return scheduler
