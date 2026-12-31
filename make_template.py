import pandas as pd

columns = [
    "Student_Name",      # Exact name shown at top of UDISE+ GP/EP screen
    "Admission_No",      # e.g., IA26-050, IC26-007, or IS26-046 (auto-sets Stream, Medium & Roll No!)
    "Subject_2",         # Leave blank for IC/IS to use ORIYA automatically, or enter to override
    "Subject_3",         # Needed for IA (e.g., EDUCATION); leave blank for IC/IS
    "Subject_4",         # Needed for IA (e.g., ECONOMICS); leave blank for IC/IS
    "Subject_5",         # Needed for IA (e.g., HISTORY); leave blank for IC/IS (defaults to MATHEMATICS for IS)
    "Subject_6",         # Needed for IA (e.g., POLITICAL SCIENCE); defaults to BANKING & INSURANCE (IC) or BIOLOGY (IS)
    "School_Distance"    # Option value: 1 (<1km), 2 (1-3km), 3 (3-5km), 4 (>5km) — defaults to 4 if blank
]

sample_data = [
    {
        "Student_Name": "SAMPLE ARTS STUDENT",
        "Admission_No": "IA26-050",
        "Subject_2": "ORIYA",
        "Subject_3": "EDUCATION",
        "Subject_4": "ECONOMICS",
        "Subject_5": "HISTORY",
        "Subject_6": "POLITICAL SCIENCE",
        "School_Distance": "4"
    },
    {
        "Student_Name": "SAMPLE COMMERCE STUDENT",
        "Admission_No": "IC26-007",
        "Subject_2": "",
        "Subject_3": "",
        "Subject_4": "",
        "Subject_5": "",
        "Subject_6": "",
        "School_Distance": "4"
    },
    {
        "Student_Name": "SAMPLE SCIENCE STUDENT",
        "Admission_No": "IS26-046",
        "Subject_2": "",
        "Subject_3": "",
        "Subject_4": "",
        "Subject_5": "",
        "Subject_6": "",
        "School_Distance": "4"
    }
]

df = pd.DataFrame(sample_data, columns=columns)
with pd.ExcelWriter("students_data.xlsx", engine="openpyxl") as writer:
    df.to_excel(writer, index=False, sheet_name="Class_XI")

print("Updated students_data.xlsx created successfully!")