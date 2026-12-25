"""Student Grade Manager - run with: streamlit run app.py"""

import sqlite3
from contextlib import closing

import pandas as pd
import streamlit as st

# Change these to match your own course
SUBJECTS = ["Maths", "Python", "DBMS", "English", "AI"]
PASS_MARK = 50
# (minimum average, grade), checked from top to bottom
GRADE_SCALE = [(90, "O"), (80, "A+"), (70, "A"), (60, "B+"), (50, "B")]
DB_FILE = "students.db"


def rerun():
    # st.rerun is new; older Streamlit versions call it experimental_rerun
    (getattr(st, "rerun", None) or st.experimental_rerun)()


def show_table(data):
    # hide_index only exists in newer Streamlit versions
    try:
        st.dataframe(data, hide_index=True)
    except TypeError:
        st.dataframe(data.set_index("Roll No"))


# ---------- Database ----------
def run_query(sql, params=()):
    """Run one SQL statement and return any rows it gives back."""
    with closing(sqlite3.connect(DB_FILE)) as conn:
        with conn:  # saves (commits) the change automatically
            return conn.execute(sql, params).fetchall()


def create_table():
    # One row per student per subject, so adding a subject needs no table change
    run_query("""CREATE TABLE IF NOT EXISTS students (
                     roll_no TEXT PRIMARY KEY,
                     name TEXT NOT NULL)""")
    run_query("""CREATE TABLE IF NOT EXISTS marks (
                     roll_no TEXT,
                     subject TEXT,
                     mark INTEGER,
                     PRIMARY KEY (roll_no, subject))""")


def save_student(roll_no, name, marks):
    # REPLACE = add a new row, or overwrite it if the roll number exists
    run_query("INSERT OR REPLACE INTO students VALUES (?, ?)", (roll_no, name))
    for subject, mark in marks.items():
        run_query("INSERT OR REPLACE INTO marks VALUES (?, ?, ?)",
                  (roll_no, subject, mark))


def delete_student(roll_no):
    run_query("DELETE FROM marks WHERE roll_no = ?", (roll_no,))
    run_query("DELETE FROM students WHERE roll_no = ?", (roll_no,))


# ---------- Grade logic ----------
def get_grade(average, lowest):
    if lowest < PASS_MARK:  # failing any one subject means fail
        return "F"
    for minimum, grade in GRADE_SCALE:
        if average >= minimum:
            return grade
    return "F"


def load_results():
    """Build one table row per student with total, average, grade and rank."""
    rows = []
    for roll_no, name in run_query("SELECT roll_no, name FROM students ORDER BY roll_no"):
        saved = dict(run_query("SELECT subject, mark FROM marks WHERE roll_no = ?", (roll_no,)))
        marks = {s: saved.get(s, 0) for s in SUBJECTS}
        total = sum(marks.values())
        average = total / len(SUBJECTS)
        grade = get_grade(average, min(marks.values()))
        rows.append({"Roll No": roll_no, "Name": name, **marks,
                     "Total": total, "Average": round(average, 2), "Grade": grade,
                     "Result": "Fail" if grade == "F" else "Pass"})
    df = pd.DataFrame(rows)
    if not df.empty:
        df["Rank"] = df["Total"].rank(ascending=False, method="min").astype(int)
    return df


# ---------- Page ----------
st.set_page_config(page_title="Student Grade Manager", page_icon="🎓", layout="wide")
create_table()
st.title("🎓 Student Grade Manager")

# Show the success message saved before the last rerun
if "message" in st.session_state:
    st.success(st.session_state.pop("message"))

tab_add, tab_records, tab_stats = st.tabs(["Add / Update", "Records", "Statistics"])

with tab_add:
    st.caption("To update a student, enter the same roll number with the new marks.")
    with st.form("student_form", clear_on_submit=False):
        roll_no = st.text_input("Roll number")
        name = st.text_input("Student name")
        columns = st.columns(len(SUBJECTS))
        marks = {}
        for column, subject in zip(columns, SUBJECTS):
            marks[subject] = column.number_input(subject, min_value=0, max_value=100, step=1)
        submitted = st.form_submit_button("Save", type="primary")

    if submitted:
        roll_no, name = roll_no.strip().upper(), name.strip()
        if not roll_no or not name:
            st.error("Please enter both roll number and name.")
        else:
            save_student(roll_no, name, marks)
            st.session_state["message"] = f"Saved {name} ({roll_no})."
            rerun()

df = load_results()

with tab_records:
    if df.empty:
        st.info("No students yet. Add one in the first tab.")
    else:
        search = st.text_input("Search by name or roll number").strip()
        shown = df
        if search:
            match = (df["Name"].str.contains(search, case=False, regex=False)
                     | df["Roll No"].str.contains(search, case=False, regex=False))
            shown = df[match]
        show_table(shown)
        st.download_button("Download all as CSV", df.to_csv(index=False),
                           "grades.csv", "text/csv")

        st.subheader("Delete a student")
        names = dict(zip(df["Roll No"], df["Name"]))
        target = st.selectbox("Select student", list(names),
                              format_func=lambda r: f"{r} - {names.get(r, '')}")
        confirm = st.checkbox("Yes, delete this student", key=f"confirm_{target}")
        if st.button("Delete", disabled=not confirm):
            delete_student(target)
            st.session_state["message"] = f"Deleted {target}."
            rerun()

with tab_stats:
    if df.empty:
        st.info("Statistics appear after you add students.")
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Students", len(df))
        c2.metric("Class average", f"{df['Average'].mean():.2f}")
        c3.metric("Pass percentage", f"{(df['Result'] == 'Pass').mean() * 100:.1f}%")
        top = df.loc[df["Total"].idxmax()]
        c4.metric("Topper", top["Name"])

        left, right = st.columns(2)
        # Progress bars instead of st.bar_chart, because the chart library
        # (altair) can be blocked by Windows security policies
        left.subheader("Subject averages")
        for subject, avg in df[SUBJECTS].mean().items():
            left.progress(int(avg), text=f"{subject}: {avg:.1f}")
        right.subheader("Grade distribution")
        for grade, count in df["Grade"].value_counts().items():
            right.progress(float(count / len(df)), text=f"{grade}: {count} student(s)")