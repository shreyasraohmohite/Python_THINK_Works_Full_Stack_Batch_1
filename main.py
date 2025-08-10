from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List, Dict
from uuid import uuid4
from datetime import datetime
import json
import os
from threading import Lock

app = FastAPI(title="Simple Job Portal (JSON file storage)")

DATA_FILE = "data.json"
_lock = Lock()

# Ensure data file exists
if not os.path.exists(DATA_FILE):
    with open(DATA_FILE, "w") as f:
        json.dump({"jobs": [], "applications": []}, f, indent=2)

# ----------------------
# Pydantic models
# ----------------------
class JobCreate(BaseModel):
    title: str
    company: str
    location: Optional[str] = None
    description: Optional[str] = None
    skills: Optional[List[str]] = None
    salary: Optional[str] = None

class Job(JobCreate):
    id: str
    created_at: str

class Applicant(BaseModel):
    name: str
    email: EmailStr
    phone: Optional[str] = None
    resume_text: Optional[str] = None
    skills: Optional[List[str]] = None

class Application(BaseModel):
    id: str
    job_id: str
    applicant: Applicant
    applied_at: str

# ----------------------
# Utility functions
# ----------------------
def _read_data() -> Dict:
    with _lock:
        with open(DATA_FILE, "r") as f:
            return json.load(f)

def _write_data(data: Dict):
    with _lock:
        with open(DATA_FILE, "w") as f:
            json.dump(data, f, indent=2)

# ----------------------
# Role check
# ----------------------
def require_hr(x_role: Optional[str] = Header(None)):
    if not x_role or x_role.lower() != "hr":
        raise HTTPException(status_code=403, detail="HR role required. Send header 'X-Role: hr'")

# ----------------------
# HR endpoints
# ----------------------
@app.post("/hr/jobs", response_model=Job)
def create_job(job_in: JobCreate, _ = Depends(require_hr)):
    data = _read_data()
    job_id = str(uuid4())
    job = Job(**job_in.dict(), id=job_id, created_at=datetime.utcnow().isoformat())
    data["jobs"].append(job.dict())
    _write_data(data)
    return job

@app.get("/hr/jobs/{job_id}/applicants", response_model=List[Application])
def get_applicants_for_job(job_id: str, _ = Depends(require_hr)):
    data = _read_data()
    if not any(j["id"] == job_id for j in data["jobs"]):
        raise HTTPException(status_code=404, detail="Job not found")
    return [Application(**a) for a in data["applications"] if a["job_id"] == job_id]

@app.get("/hr/companies/{company}/applicants", response_model=List[Application])
def get_applicants_for_company(company: str, _ = Depends(require_hr)):
    data = _read_data()
    job_ids = {j["id"] for j in data["jobs"] if j["company"].lower() == company.lower()}
    return [Application(**a) for a in data["applications"] if a["job_id"] in job_ids]

# ----------------------
# Candidate endpoints
# ----------------------
@app.get("/jobs", response_model=List[Job])
def list_jobs(company: Optional[str] = None):
    data = _read_data()
    jobs = [Job(**j) for j in data["jobs"]]
    if company:
        jobs = [j for j in jobs if j.company.lower() == company.lower()]
    return jobs

@app.get("/jobs/{job_id}", response_model=Job)
def get_job(job_id: str):
    data = _read_data()
    for j in data["jobs"]:
        if j["id"] == job_id:
            return Job(**j)
    raise HTTPException(status_code=404, detail="Job not found")

@app.post("/jobs/{job_id}/apply", response_model=Application)
def apply_to_job(job_id: str, applicant: Applicant):
    data = _read_data()
    if not any(j["id"] == job_id for j in data["jobs"]):
        raise HTTPException(status_code=404, detail="Job not found")
    app_id = str(uuid4())
    application = Application(id=app_id, job_id=job_id, applicant=applicant, applied_at=datetime.utcnow().isoformat())
    data["applications"].append(application.dict())
    _write_data(data)
    return application

@app.get("/applicants/{email}/applications", response_model=List[Application])
def get_applications_by_email(email: str):
    data = _read_data()
    return [Application(**a) for a in data["applications"] if a["applicant"]["email"].lower() == email.lower()]

# ----------------------
# Debug
# ----------------------
@app.get("/admin/data")
def get_raw_data(_ = Depends(require_hr)):
    return _read_data()


# ---------- Static HTML ----------
app.mount("/styles", StaticFiles(directory="styles"), name="styles")

@app.get("/", response_class=FileResponse)
def serve_index():
    return FileResponse("index.html")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("job_portal:app", host="0.0.0.0", port=8000, reload=True)
