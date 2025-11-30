from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
from typing import List, Dict, Any
import csv
import io
import logging
import os
from datetime import datetime

from app.db.database import get_db
from app.db.models import Claim
from app.services.scraper import ClaimProcessor
from app.services.pdf_generator import PDFGenerator
from app.services.submission import SubmissionBot
from app.services.pricing import PriceEstimator

# Logging Setup
logging.basicConfig(
    filename='data/system_activity.log',
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("API")

app = FastAPI(title="ScanLily Automation API v4.5")

@app.get("/", response_class=HTMLResponse)
def read_root(db: Session = Depends(get_db)):
    """Visual Dashboard for Debugging"""
    claims = db.query(Claim).order_by(Claim.updated_at.desc()).limit(20).all()

    html_content = """
    <html>
        <head>
            <title>Claim Bot Dashboard</title>
            <style>
                body { font-family: sans-serif; padding: 20px; background: #f4f4f9; }
                h1 { color: #333; }
                table { width: 100%; border-collapse: collapse; background: white; box-shadow: 0 1px 3px rgba(0,0,0,0.2); }
                th, td { padding: 12px; border-bottom: 1px solid #ddd; text-align: left; }
                th { background-color: #4CAF50; color: white; }
                tr:hover { background-color: #f5f5f5; }
                .status-ready { color: green; font-weight: bold; }
                .status-submitted { color: blue; }
                .status-failed { color: red; }
            </style>
        </head>
        <body>
            <h1>🤖 Claim Automation Dashboard</h1>
            <p>System Status: <strong>Active</strong> | Database: <strong>SQLite</strong></p>

            <h2>Recent Claims</h2>
            <table>
                <tr>
                    <th>Serial</th>
                    <th>Item</th>
                    <th>Value ($)</th>
                    <th>Carrier</th>
                    <th>Status</th>
                    <th>PDF</th>
                    <th>Retries</th>
                </tr>
    """

    for c in claims:
        status_class = f"status-{c.status.lower().replace(' ', '-')}"
        pdf_link = f'<a href="/files/{os.path.basename(c.pdf_path)}">View</a>' if c.pdf_path else "Pending"
        html_content += f"""
        <tr>
            <td>{c.serial_number}</td>
            <td>{c.item_name}</td>
            <td>${c.estimated_value}</td>
            <td>{c.carrier}</td>
            <td class="{status_class}">{c.status}</td>
            <td>{pdf_link}</td>
            <td>{c.retries}</td>
        </tr>
        """

    html_content += """
            </table>
        </body>
    </html>
    """
    return html_content

@app.get("/health")
def health_check():
    return {"status": "active", "system": "Linux VM Automation v4.5"}

@app.post("/ingest/csv")
async def ingest_csv(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """
    Ingests CSV, calculates Estimated Value (Cache/eBay/Heuristic), and populates DB.
    """
    try:
        content = await file.read()
        decoded = content.decode('utf-8')
        csv_reader = csv.DictReader(io.StringIO(decoded))

        processor = ClaimProcessor(db)
        results = []

        for row in csv_reader:
            item_data = {
                "item_name": row.get("Item Name"),
                "brand": row.get("Brand"),
                "model_number": row.get("Model Number"),
                "serial_number": row.get("Serial Number"),
                "description": row.get("Description"),
                "location": row.get("Location"),
                "category": row.get("Category"),
                "claim_id": row.get("Claim ID")
            }

            # Calculate Price Estimate (with DB injection for Cache)
            est_val = await PriceEstimator.estimate_value(db, item_data["brand"], item_data["model_number"])

            # Process Item
            claim = processor.process_item(item_data)
            if claim:
                # Update estimated value
                claim.estimated_value = est_val
                db.commit()
                results.append({"serial": claim.serial_number, "value": est_val})

        return {"status": "processed", "count": len(results), "items": results}
    except Exception as e:
        logger.error(f"Ingestion Error: {e}")
        return {"status": "error", "message": str(e)}

@app.post("/claims/{serial}/generate-pdf")
def generate_pdf(serial: str, db: Session = Depends(get_db)):
    claim = db.query(Claim).filter(Claim.serial_number == serial).first()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    pdf_svc = PDFGenerator(db)
    result = pdf_svc.generate_pdf_for_claim(claim.id)
    return result

@app.post("/claims/{serial}/submit")
async def submit_claim(serial: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """
    Triggers async submission with retries.
    """
    claim = db.query(Claim).filter(Claim.serial_number == serial).first()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    bot = SubmissionBot()

    # Async Task Wrapper
    async def run_submission():
        from app.db.database import SessionLocal
        bg_db = SessionLocal()
        try:
            bg_claim = bg_db.query(Claim).filter(Claim.serial_number == serial).first()
            if not bg_claim: return

            def db_callback(status, retries, uploaded_at, carrier):
                bg_claim.status = status
                bg_claim.retries = retries
                bg_claim.uploaded_at = uploaded_at
                bg_claim.carrier = carrier
                bg_db.commit()

            await bot.submit_claim_async({
                "claim_id": bg_claim.claim_id,
                "pdf_path": bg_claim.pdf_path,
                "brand": bg_claim.brand
            }, db_callback=db_callback)
        finally:
            bg_db.close()

    background_tasks.add_task(run_submission)

    return {"status": "Submission Queued", "claim_id": claim.claim_id}

@app.get("/claims", response_model=List[Dict[str, Any]])
def list_claims(db: Session = Depends(get_db)):
    claims = db.query(Claim).all()
    return [{
        "serial": c.serial_number,
        "item": c.item_name,
        "status": c.status,
        "carrier": c.carrier,
        "value": c.estimated_value,
        "retries": c.retries,
        "locked": c.is_locked,
        "pdf": c.pdf_path
    } for c in claims]

@app.get("/files/list")
def list_files():
    files = []
    ready_dir = "data/claim_packages_ready_for_filing"
    if os.path.exists(ready_dir):
        for f in os.listdir(ready_dir):
            files.append(f)
    return {"files": files}
