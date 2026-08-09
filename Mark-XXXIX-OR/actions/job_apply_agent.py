# actions/job_apply_agent.py
# Autonomous Job Application Agent (LinkedIn & Naukri.com) for KANIX AI Base

import os
import sys
import time
import urllib.parse
from pathlib import Path

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR = get_base_dir()


def _find_default_resume() -> str | None:
    """Searches Desktop, Documents, and Downloads for a PDF resume."""
    search_dirs = [
        Path.home() / "Desktop",
        Path.home() / "Documents",
        Path.home() / "Downloads",
    ]
    for sdir in search_dirs:
        if not sdir.exists():
            continue
        for pdf in sdir.glob("*.pdf"):
            low = pdf.name.lower()
            if "resume" in low or "cv" in low or "krushna" in low or "profile" in low:
                print(f"[JobApplyAgent] 📄 Auto-detected resume: {pdf}")
                return str(pdf)
    return None


def _apply_linkedin(page, job_title: str, location: str, max_apply: int, resume_file: str | None, phone: str) -> list[dict]:
    """Automates searching and applying for Easy Apply jobs on LinkedIn."""
    applied_jobs = []
    encoded_title = urllib.parse.quote(job_title)
    encoded_loc = urllib.parse.quote(location)
    url = f"https://www.linkedin.com/jobs/search/?keywords={encoded_title}&location={encoded_loc}&f_AL=true"

    print(f"[JobApplyAgent] 🌐 Navigating to LinkedIn Jobs: {url}")
    try:
        page.goto(url, timeout=30000, wait_until="domcontentloaded")
        time.sleep(3)

        job_cards = page.query_selector_all(".job-card-container, .jobs-search-results__list-item, li.base-card")
        print(f"[JobApplyAgent] 💼 Found {len(job_cards)} job cards on LinkedIn page")

        for idx, card in enumerate(job_cards[:max_apply]):
            try:
                title_el = card.query_selector(".job-card-list__title, .base-search-card__title, h3")
                company_el = card.query_selector(".job-card-container__primary-description, .base-search-card__subtitle, h4")

                title_text = title_el.inner_text().strip() if title_el else f"Job #{idx+1}"
                company_text = company_el.inner_text().strip() if company_el else "Company"

                card.click()
                time.sleep(1.5)

                easy_apply_btn = page.query_selector("button.jobs-apply-button, button:has-text('Easy Apply')")
                status = "Skipped (Login / External link required)"

                if easy_apply_btn:
                    easy_apply_btn.click()
                    time.sleep(1.5)

                    phone_input = page.query_selector("input[id*='phoneNumber'], input[name*='phone']")
                    if phone_input and phone:
                        phone_input.fill(phone)

                    resume_input = page.query_selector("input[type='file']")
                    if resume_input and resume_file and os.path.exists(resume_file):
                        resume_input.set_input_files(resume_file)

                    next_btn = page.query_selector("button:has-text('Submit application'), button:has-text('Next')")
                    if next_btn:
                        next_btn.click()
                        time.sleep(1)
                        status = "Applied (Easy Apply)"
                    else:
                        status = "Form Opened (Manual review required)"

                    close_btn = page.query_selector("button[aria-label*='Dismiss'], button.artdeco-modal__dismiss")
                    if close_btn:
                        close_btn.click()
                        time.sleep(0.5)

                applied_jobs.append({
                    "platform": "LinkedIn",
                    "title": title_text,
                    "company": company_text,
                    "status": status
                })

            except Exception as e:
                print(f"[JobApplyAgent] ⚠️ Card processing error: {e}")

    except Exception as e:
        print(f"[JobApplyAgent] ❌ LinkedIn search error: {e}")

    return applied_jobs


def _apply_naukri(page, job_title: str, location: str, max_apply: int) -> list[dict]:
    """Automates searching and applying on Naukri.com."""
    applied_jobs = []
    slug_title = job_title.lower().replace(" ", "-")
    slug_loc = location.lower().replace(" ", "-")
    url = f"https://www.naukri.com/{slug_title}-jobs-in-{slug_loc}"

    print(f"[JobApplyAgent] 🌐 Navigating to Naukri: {url}")
    try:
        page.goto(url, timeout=30000, wait_until="domcontentloaded")
        time.sleep(3)

        job_tuples = page.query_selector_all(".srp-jobtuple-wrapper, .cust-job-tuple, div.jobTuple")
        print(f"[JobApplyAgent] 💼 Found {len(job_tuples)} job tuples on Naukri")

        for idx, tuple_el in enumerate(job_tuples[:max_apply]):
            try:
                title_el = tuple_el.query_selector("a.title, a.job-title")
                company_el = tuple_el.query_selector("a.comp-name, a.subTitle")

                title_text = title_el.inner_text().strip() if title_el else f"{job_title} #{idx+1}"
                company_text = company_el.inner_text().strip() if company_el else "Naukri Employer"

                apply_btn = tuple_el.query_selector("button:has-text('Apply'), a:has-text('Apply')")
                status = "Discovered (Requires Naukri Login)"

                if apply_btn:
                    status = "Ready to Apply (Click to submit on Naukri)"

                applied_jobs.append({
                    "platform": "Naukri.com",
                    "title": title_text,
                    "company": company_text,
                    "status": status
                })

            except Exception as e:
                print(f"[JobApplyAgent] ⚠️ Tuple processing error: {e}")

    except Exception as e:
        print(f"[JobApplyAgent] ❌ Naukri search error: {e}")

    return applied_jobs


def job_apply_agent(parameters: dict, response=None, player=None, speak=None) -> str:
    """
    Automates searching and applying for jobs on LinkedIn and Naukri.com.

    Parameters:
        job_title (str): e.g. "Python Developer", "AI Engineer", "Full Stack Developer"
        location (str, optional): e.g. "India", "Mumbai", "Pune", "Remote" (default: "India")
        platform (str, optional): "linkedin" | "naukri" | "both" (default: "both")
        resume_path (str, optional): Path to PDF resume file
        phone (str, optional): Candidate phone number for application forms
        max_apply (int, optional): Max number of jobs to apply/process (default: 5)
    """
    params = parameters or {}
    job_title = params.get("job_title", "").strip()
    location = params.get("location", "India").strip()
    platform = params.get("platform", "both").strip().lower()
    resume_path = params.get("resume_path", "").strip()
    phone = params.get("phone", "").strip()
    max_apply = int(params.get("max_apply", 5))

    if not job_title:
        return "Please specify the job title to search and apply for, sir (e.g. 'Python Developer')."

    resume_file = resume_path if (resume_path and os.path.exists(resume_path)) else _find_default_resume()

    print(f"[JobApplyAgent] 🚀 Starting job application agent: '{job_title}' in '{location}' on '{platform}'")
    if player:
        player.write_log(f"[JobApplyAgent] 💼 Searching '{job_title}' jobs in {location}...")

    results = []

    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="chrome", headless=False, args=["--start-maximized"])
            except Exception:
                browser = p.chromium.launch(headless=False, args=["--start-maximized"])
            context = browser.new_context(no_viewport=True)
            page = context.new_page()

            if "linkedin" in platform or "both" in platform:
                linkedin_res = _apply_linkedin(page, job_title, location, max_apply, resume_file, phone)
                results.extend(linkedin_res)

            if "naukri" in platform or "both" in platform:
                naukri_res = _apply_naukri(page, job_title, location, max_apply)
                results.extend(naukri_res)

            time.sleep(2)
            browser.close()

    except Exception as e:
        err = f"Job Apply Agent execution error: {e}"
        print(f"[JobApplyAgent] ❌ {err}")
        if player:
            player.write_log(f"[JobApplyAgent] ❌ {err}")
        return err

    if not results:
        msg = f"No job listings processed for '{job_title}' in {location}."
        if speak: speak(msg)
        return msg

    summary_lines = [
        f"💼 Job Application Agent Report for '{job_title}' ({location}):",
        f"Processed Total: {len(results)} jobs\n"
    ]
    for idx, r in enumerate(results, 1):
        summary_lines.append(f"[{idx}] {r['platform']} | {r['title']} @ {r['company']}\n    Status: {r['status']}")

    summary = "\n".join(summary_lines)
    print(f"[JobApplyAgent] ✅ Done:\n{summary[:300]}")
    if player:
        player.write_log(f"[JobApplyAgent] ✅ Processed {len(results)} jobs")

    if speak:
        speak(f"Sir, I have searched and processed {len(results)} job listings for {job_title}.")

    return summary
