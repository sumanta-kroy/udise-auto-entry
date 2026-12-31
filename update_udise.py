import os
import random
import re
import time
import pandas as pd
from playwright.sync_api import sync_playwright

EXCEL_FILE = "students_data.xlsx"
LOG_FILE = "progress_log.csv"
MAX_STUDENTS = 360

def normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", str(name or "")).strip().upper()

def is_row_all_green(row_loc) -> bool:
    return "Completed" in row_loc.inner_text()

def are_three_tabs_green(row_loc) -> bool:
    """
    Only fast-track when Entry Status is 'In-Progress' AND FP button is actually green
    (not red/pink RGB). Never fast-track 'Not Started' rows!
    """
    txt = row_loc.inner_text()
    if "In-Progress" not in txt:
        return False
    try:
        return row_loc.evaluate("""(tr) => {
            const fp = Array.from(tr.querySelectorAll('a, button, span')).find(x => x.innerText.trim() === 'FP');
            if (!fp) return false;
            const node = fp.closest('a, button') || fp;
            const bg = window.getComputedStyle(node).backgroundColor;
            const m = bg.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)/);
            // Green background has Green channel > 110 and significantly higher than Red channel
            return m ? (parseInt(m[2]) > 110 && parseInt(m[2]) > parseInt(m[1]) + 30) : false;
        }""")
    except Exception:
        return False

def get_row_student_name(row_loc) -> str:
    cells = row_loc.locator("td")
    if cells.count() >= 3:
        txt = cells.nth(2).inner_text().strip()
        return txt.splitlines()[0].strip()
    return ""

def parse_admission_details(adm_no: str, row: pd.Series) -> dict:
    adm = str(adm_no).strip().upper()
    digits = re.findall(r"\d+", adm)
    roll_no = digits[-1][-3:].zfill(3) if digits else ""
    if adm.startswith("IC"):
        stream_val, medium_val = "3", "19"
        defaults = {"Subject_2": "ORIYA", "Subject_3": "", "Subject_4": "", "Subject_5": "", "Subject_6": "BANKING & INSURANCE"}
    elif adm.startswith("IS"):
        stream_val, medium_val = "2", "19"
        defaults = {"Subject_2": "ORIYA", "Subject_3": "", "Subject_4": "", "Subject_5": "MATHEMATICS", "Subject_6": "BIOLOGY"}
    else:
        stream_val, medium_val = "1", "12"
        defaults = {"Subject_2": "", "Subject_3": "", "Subject_4": "", "Subject_5": "", "Subject_6": ""}
    subjects = {}
    for key, default_sub in defaults.items():
        excel_val = str(row.get(key, "")).strip()
        subjects[key] = excel_val if excel_val and excel_val.lower() != "nan" else default_sub
    dist = str(row.get("School_Distance", "")).strip()
    if not dist or dist.lower() == "nan":
        dist = "4"
    return {"adm_no": adm, "roll_no": roll_no, "stream": stream_val, "medium": medium_val, "subjects": subjects, "distance": dist}

def log_result(student_name: str, adm_no: str, roll_no: str, height: str, weight: str, status: str, message: str = ""):
    row = pd.DataFrame([{
        "Timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "Student_Name": student_name,
        "Admission_No": adm_no,
        "Roll_No": roll_no,
        "Height_cm": height,
        "Weight_kg": weight,
        "Status": status,
        "Message": message
    }])
    header = not pd.io.common.file_exists(LOG_FILE)
    row.to_csv(LOG_FILE, mode="a", header=header, index=False)

def wait_for_preloader(page):
    preloader = page.locator("#preloader")
    if preloader.count() > 0:
        try:
            preloader.first.wait_for(state="hidden", timeout=25000)
        except Exception:
            pass

def dismiss_popups(page, wait_for_modal: bool = False):
    wait_for_preloader(page)
    checks = 12 if wait_for_modal else 1

    for _ in range(checks):
        # 1. If "out of school" warning appears, click Cancel (.swal2-cancel)
        oos = page.locator(".swal2-popup").filter(has_text=re.compile(r"out of school", re.IGNORECASE))
        if oos.count() > 0 and oos.first.is_visible():
            page.locator(".swal2-cancel").first.click(force=True)
            page.wait_for_timeout(300)
            return

        # 2. Prioritize 'Okay' / 'OK' / 'Confirm' FIRST (so 'Close' is never clicked on confirmation dialogs!)
        ok_btn = page.get_by_role("button", name=re.compile(r"^(Okay|OK|Confirm)$", re.IGNORECASE)).locator("visible=true")
        if ok_btn.count() > 0:
            ok_btn.first.click(force=True)
            page.wait_for_timeout(400)
            return

        # 3. Otherwise click 'Close' (used on 'General data updated successfully.' & 'School Information')
        close_btn = page.get_by_role("button", name=re.compile(r"^Close$", re.IGNORECASE)).locator("visible=true")
        if close_btn.count() > 0:
            close_btn.first.click(force=True)
            page.wait_for_timeout(350)
            return

        if wait_for_modal:
            page.wait_for_timeout(350)

def select_ng_subject(page, container_id: str, subject_name: str):
    subject_name = str(subject_name).strip().upper()
    if not subject_name:
        return
    container = page.locator(f"#{container_id}")
    if subject_name in container.inner_text().upper():
        return
    box = container.locator("input").first
    box.click()
    page.wait_for_timeout(200)
    box.fill(subject_name.split()[0])
    page.wait_for_timeout(450)
    opt = page.locator(".ng-option").filter(
        has_text=re.compile(rf"^{re.escape(subject_name)}$", re.IGNORECASE)
    )
    if opt.count() > 0:
        opt.first.click()
    else:
        page.locator(".ng-option").filter(
            has_text=re.compile(re.escape(subject_name), re.IGNORECASE)
        ).first.click()
    page.wait_for_timeout(200)

def open_class_xi_table(page):
    for attempt in range(3):
        try:
            if "viewStudentDetails/cy/11" in page.url:
                page.locator("table tbody tr").first.wait_for(state="visible", timeout=25000)
                page.wait_for_timeout(500)
                return

            dismiss_popups(page, wait_for_modal=False)

            dash_btn = page.get_by_role("button", name="Back To School Dashboard")
            if dash_btn.count() > 0 and dash_btn.first.is_visible():
                dash_btn.first.click()
                page.wait_for_timeout(1500)
            elif "schoolDashboard/cy" not in page.url:
                page.locator("a, span, div").filter(has_text=re.compile(r"^School Dashboard$")).first.click()
                page.wait_for_timeout(1500)

            dismiss_popups(page, wait_for_modal=True)

            xi_btn = page.get_by_role("button", name=re.compile(r"^XI\b")).locator("visible=true")
            vm_btn = page.locator("button, a").filter(has_text="View/Manage").locator("visible=true")

            if vm_btn.count() == 0:
                xi_btn.first.wait_for(state="visible", timeout=30000)
                dismiss_popups(page, wait_for_modal=False)
                xi_btn.first.click()
                page.wait_for_timeout(700)

            page.locator("button, a").filter(has_text="View/Manage").locator("visible=true").first.click()
            page.locator("table tbody tr").first.wait_for(state="visible", timeout=25000)
            page.wait_for_timeout(500)
            return
        except Exception:
            print(f"[WARN] Slow page load on dashboard (attempt {attempt + 1}/3), retrying...")
            page.wait_for_timeout(2500)
    raise RuntimeError("Could not open Class XI table after 3 attempts due to slow network.")

def find_next_incomplete_student(page, skipped_names: set, start_page: int = 1):
    open_class_xi_table(page)
    page_num = 1

    while page_num < start_page:
        next_page_btn = page.get_by_role("button", name="Next page")
        if next_page_btn.count() > 0 and next_page_btn.is_enabled():
            next_page_btn.click()
            page.wait_for_timeout(900)
            page_num += 1
        else:
            break

    while True:
        rows = page.locator("table tbody tr")
        row_count = rows.count()
        print(f"Scanning table page {page_num} ({row_count} students)...")

        for i in range(row_count):
            row_loc = rows.nth(i)
            name = get_row_student_name(row_loc)
            norm = normalize_name(name)
            if not norm or norm in skipped_names:
                continue
            if not is_row_all_green(row_loc):
                return row_loc, name, page_num

        next_page_btn = page.get_by_role("button", name="Next page")
        if next_page_btn.count() > 0 and next_page_btn.is_enabled():
            next_page_btn.click()
            page.wait_for_timeout(1000)
            page_num += 1
        else:
            return None, "", page_num

def main():
    df = pd.read_excel(EXCEL_FILE, dtype=str).fillna("")
    df["NORM_NAME"] = df["Student_Name"].apply(normalize_name)
    skipped_names = set()

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=r"C:\udise_chrome_profile",
            channel="chrome",
            headless=False,
            ignore_default_args=["--enable-automation", "--no-sandbox"],
            args=["--start-maximized"]
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://udiseplus.gov.in")

        print("\n>>> Please log in to UDISE+ in Chrome (User ID, Password & CAPTCHA).")
        print(">>> Once 'School Dashboard' loads in any tab, the script will start automatically!\n")

        logged_in_page = None
        for _ in range(180):
            for pg in context.pages:
                try:
                    if not pg.is_closed() and pg.locator("text=School Dashboard").count() > 0:
                        if pg.locator("text=School Dashboard").first.is_visible():
                            logged_in_page = pg
                            break
                except Exception:
                    pass
            if logged_in_page:
                break
            time.sleep(1)

        if not logged_in_page:
            print("[STOP] Login timed out after 3 minutes.")
            return

        page = logged_in_page
        page.bring_to_front()
        page.set_default_timeout(35000)
        print("Login detected! Starting student updates...")

        current_page = 1
        for count in range(1, MAX_STUDENTS + 1):
            while os.path.exists("PAUSE.flag"):
                time.sleep(0.5)

            row_loc, raw_name, current_page = find_next_incomplete_student(page, skipped_names, current_page)
            if not raw_name:
                print("\n[ALL DONE] Every Class XI student is Completed!")
                break

            norm_name = normalize_name(raw_name)
            matches = df[df["NORM_NAME"] == norm_name]
            if matches.empty:
                print(f"[{count}] SKIPPED (Not in Excel): {raw_name}")
                log_result(raw_name, "", "", "", "", "SKIPPED", "Name not found in students_data.xlsx")
                skipped_names.add(norm_name)
                continue

            row = matches.iloc[0]
            info = parse_admission_details(row["Admission_No"], row)
            height_val = str(random.randint(150, 160))
            weight_val = str(random.randint(50, 60))
            print(f"[{count}] Opening & Updating: {raw_name} | Adm: {info['adm_no']} | Roll: {info['roll_no']} | Stream: {info['stream']} | H:{height_val} W:{weight_val}")

            try:
                # FAST-TRACK: If GP, EP, and FP are already green, jump straight to Profile Preview!
                if are_three_tabs_green(row_loc):
                    print(f"   -> GP/EP/FP already green for {raw_name}. Completing Profile Preview directly...")
                    row_loc.locator("a").filter(has_text="FP").first.click()
                    page.wait_for_timeout(1000)
                    page.locator("#stepper").get_by_text("Profile Preview").click()
                    page.wait_for_timeout(1000)
                    page.get_by_role("button", name="Save").locator("visible=true").first.click()
                    dismiss_popups(page, wait_for_modal=True)  # Clicks 'Okay' on "Are you sure you want to complete?"
                    dismiss_popups(page, wait_for_modal=True)  # Clicks 'Okay' on "Data completion is complete."
                    log_result(raw_name, info["adm_no"], info["roll_no"], "", "", "DONE", "Completed Profile Preview (Fast-Track)")
                    skipped_names.add(norm_name)
                    open_class_xi_table(page)
                    continue
                row_loc.locator("a").filter(has_text="GP").first.click()
                page.wait_for_timeout(1200)
                dismiss_popups(page, wait_for_modal=False)

                page.evaluate("""() => {
                    const labels = Array.from(document.querySelectorAll('label, span, p, div'));
                    const q18 = labels.find(el => el.children.length === 0 && el.innerText.includes('4.1.18'));
                    if (q18 && q18.parentElement) {
                        const yesLbl = Array.from(q18.parentElement.querySelectorAll('label')).find(l => l.innerText.trim() === 'Yes');
                        if (yesLbl) yesLbl.click();
                    }
                    const q19 = labels.find(el => el.children.length === 0 && el.innerText.includes('4.1.19'));
                    if (q19 && q19.parentElement) {
                        const noLbl = Array.from(q19.parentElement.querySelectorAll('label')).find(l => l.innerText.trim() === 'No');
                        if (noLbl) noLbl.click();
                    }
                }""")
                page.wait_for_timeout(300)
                dismiss_popups(page, wait_for_modal=False)

                bg = page.locator("#bloodGroup")
                if bg.count() > 0 and bg.is_enabled() and bg.input_value().strip() == "":
                    bg.select_option("3")

                page.get_by_role("button", name="Save").click()
                wait_for_preloader(page)
                page.wait_for_timeout(500)

                if page.get_by_text("ER1065", exact=False).count() > 0 or page.get_by_text("already registered with 5 students", exact=False).count() > 0:
                    print(f"   -> ER1065 duplicate mobile detected for {raw_name}. Replacing with random 10-digit number...")
                    dismiss_popups(page, wait_for_modal=True)
                    random_mobile = str(random.choice([7, 8, 9])) + "".join([str(random.randint(0, 9)) for _ in range(9)])
                    mob_inputs = page.locator("input[formcontrolname*='mobile' i], input[id*='mobile' i]")
                    if mob_inputs.count() >= 1 and mob_inputs.nth(0).is_enabled():
                        mob_inputs.nth(0).fill(random_mobile)
                    if mob_inputs.count() >= 2 and mob_inputs.nth(1).is_enabled():
                        mob_inputs.nth(1).fill("")
                    page.get_by_role("button", name="Save").click()
                    dismiss_popups(page, wait_for_modal=True)
                else:
                    dismiss_popups(page, wait_for_modal=True)

                page.locator("#stepper").get_by_text("Enrolment Profile").click()
                page.wait_for_timeout(900)

                page.locator("#admNo").fill(info["adm_no"])
                page.locator("#rollNo").fill(info["roll_no"])
                page.locator("#medium").select_option(info["medium"])
                page.get_by_label("Default select example").nth(1).select_option(info["stream"])
                page.wait_for_timeout(900)

                select_ng_subject(page, "subject2", info["subjects"]["Subject_2"])
                select_ng_subject(page, "subject3", info["subjects"]["Subject_3"])
                select_ng_subject(page, "subject4", info["subjects"]["Subject_4"])
                select_ng_subject(page, "subject5", info["subjects"]["Subject_5"])
                select_ng_subject(page, "subject6", info["subjects"]["Subject_6"])

                page.get_by_role("button", name="Save").click()
                dismiss_popups(page, wait_for_modal=True)

                page.locator("#stepper").get_by_text("Facility Profile").click()
                page.wait_for_timeout(900)

                fac_no = page.locator("#facProvided").get_by_role("radio", name="No")
                if fac_no.count() > 0 and fac_no.is_enabled():
                    page.locator("#facProvided label").filter(has_text=re.compile(r"^No$")).first.click()

                for radio_id in ["olympdsNlcN", "nccN", "nssN", "scoutsN"]:
                    lbl = page.locator(f"label[for='{radio_id}']")
                    if lbl.count() > 0 and lbl.first.is_visible():
                        lbl.first.click()

                page.locator("#height").fill(height_val)
                page.locator("#weight").fill(weight_val)
                page.locator("#schoolDistance").select_option(info["distance"])

                par_ed = page.locator("#parEducation")
                if par_ed.count() > 0 and par_ed.is_enabled():
                    par_ed.select_option("3")

                page.get_by_role("button", name="Save").click()
                dismiss_popups(page, wait_for_modal=True)
                page.wait_for_timeout(600)

                # Click 'Next' button on FP so UDISE+ marks FP green before Profile Preview
                next_btn = page.get_by_role("button", name="Next").locator("visible=true")
                if next_btn.count() > 0:
                    next_btn.first.click()
                else:
                    page.locator("#stepper").get_by_text("Profile Preview").click()
                wait_for_preloader(page)
                page.wait_for_timeout(800)

                # Final Save on Profile Preview
                save_btn = page.get_by_role("button", name="Save").locator("visible=true")
                if save_btn.count() > 0:
                    save_btn.first.click()
                    dismiss_popups(page, wait_for_modal=True)
                    dismiss_popups(page, wait_for_modal=True)

                log_result(raw_name, info["adm_no"], info["roll_no"], height_val, weight_val, "DONE", "Updated successfully")
                skipped_names.add(norm_name)
                open_class_xi_table(page)

            except Exception as e:
                print(f"[ERROR] Failed on {raw_name}: {e}")
                log_result(raw_name, info["adm_no"], info["roll_no"], height_val, weight_val, "ERROR", str(e))
                print("Pausing script — Chrome will stay open until you click Stop in the GUI.")
                while True:
                    time.sleep(1)

if __name__ == "__main__":
    main()