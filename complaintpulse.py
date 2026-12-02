import sqlite3
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

# ---------------------------------------------------------------- CONSTANTS
DB_FILE = "complaintpulse_v3.db"
ALL = "All"

CATEGORIES = {"Road Damage": 2, "Garbage": 1, "Water": 2,
              "Drainage": 2, "Streetlight": 1, "Other": 1}
URGENCY = {"Low": 1, "Medium": 2, "High": 3, "Critical": 4}
STATUSES = ["Pending", "In Progress", "Resolved"]

PRIORITY_COLORS = {"Critical": "#f8d7da", "High": "#ffe5d0",
                   "Medium": "#fff8d6", "Low": "#e2f3e5"}

# Column positions in a database row
ID, NAME, LOCATION, CATEGORY, DESC, URGENCY_COL, SCORE, PRIORITY, STATUS, DATE = range(10)


# ---------------------------------------------------------------- DATABASE
class ComplaintDB:
    """All database work lives here."""

    def __init__(self, path=DB_FILE):
        self.conn = sqlite3.connect(path)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS complaints(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT, location TEXT, category TEXT, description TEXT,
                urgency TEXT, score INTEGER, priority TEXT,
                status TEXT DEFAULT 'Pending', date TEXT
            )
        """)
        self.conn.commit()

    def add(self, data):
        self.conn.execute("""
            INSERT INTO complaints(name, location, category, description,
                                   urgency, score, priority, status, date)
            VALUES(?,?,?,?,?,?,?,?,?)
        """, data)
        self.conn.commit()

    def search(self, text="", category=ALL, status=ALL):
        """Return complaints matching the search text and filters,
        highest priority first."""
        sql = "SELECT * FROM complaints WHERE 1=1"
        params = []

        text = text.strip()
        if text:
            # Escape LIKE wildcards so "50%" or "a_b" are searched literally
            safe = (text.replace("\\", "\\\\")
                        .replace("%", "\\%").replace("_", "\\_"))
            like = f"%{safe}%"
            sql += (" AND (name LIKE ? ESCAPE '\\' OR location LIKE ? ESCAPE '\\'"
                    " OR description LIKE ? ESCAPE '\\' OR category LIKE ? ESCAPE '\\')")
            params += [like] * 4

        if category != ALL:
            sql += " AND category = ?"
            params.append(category)

        if status != ALL:
            sql += " AND status = ?"
            params.append(status)

        sql += " ORDER BY score DESC, id DESC"
        return self.conn.execute(sql, params).fetchall()

    def update_status(self, complaint_id, status):
        self.conn.execute("UPDATE complaints SET status=? WHERE id=?",
                          (status, complaint_id))
        self.conn.commit()

    def delete(self, complaint_id):
        self.conn.execute("DELETE FROM complaints WHERE id=?", (complaint_id,))
        self.conn.commit()

    def total(self):
        return self.conn.execute("SELECT COUNT(*) FROM complaints").fetchone()[0]

    def status_counts(self):
        return [self.conn.execute(
            "SELECT COUNT(*) FROM complaints WHERE status=?", (s,)
        ).fetchone()[0] for s in STATUSES]

    def close(self):
        self.conn.close()


# ---------------------------------------------------------------- APP
class ComplaintPulse:

    COLUMNS = ("ID", "Name", "Location", "Category",
               "Score", "Priority", "Status", "Date & Time")

    def __init__(self, root):
        self.db = ComplaintDB()
        self.root = root
        root.title("ComplaintPulse")
        root.geometry("1150x700")
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.search_var = tk.StringVar()
        self.category_var = tk.StringVar(value=ALL)
        self.status_var = tk.StringVar(value=ALL)

        self.build_header()
        self.build_filters()
        self.build_table()

        # Live search: refresh every time the search text changes
        self.search_var.trace_add("write", lambda *_: self.refresh())
        self.refresh()

    # ------------------------------------------------------------ UI BUILD
    def build_header(self):
        tk.Label(self.root, text="ComplaintPulse",
                 font=("Arial", 22, "bold")).pack(pady=(10, 4))

        bar = tk.Frame(self.root)
        bar.pack(pady=4)
        tk.Button(bar, text="Register Complaint", width=20,
                  command=self.form).pack(side="left", padx=5)
        tk.Button(bar, text="Update Selected Status", width=20,
                  command=self.update_status).pack(side="left", padx=5)
        tk.Button(bar, text="View Details", width=20,
                  command=self.show_details).pack(side="left", padx=5)
        tk.Button(bar, text="Delete Selected", width=20, fg="#b00020",
                  command=self.delete_complaint).pack(side="left", padx=5)

        self.stats = tk.Label(self.root, font=("Arial", 12))
        self.stats.pack(pady=4)

    def build_filters(self):
        box = tk.LabelFrame(self.root, text=" Search & Filter ", padx=10, pady=8)
        box.pack(fill="x", padx=10, pady=4)

        tk.Label(box, text="Search:").grid(row=0, column=0, sticky="w")
        entry = tk.Entry(box, textvariable=self.search_var, width=30)
        entry.grid(row=0, column=1, padx=(4, 16))
        entry.focus_set()

        tk.Label(box, text="Category:").grid(row=0, column=2, sticky="w")
        cat = ttk.Combobox(box, textvariable=self.category_var, state="readonly",
                           values=[ALL] + list(CATEGORIES), width=14)
        cat.grid(row=0, column=3, padx=(4, 16))
        cat.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        tk.Label(box, text="Status:").grid(row=0, column=4, sticky="w")
        sta = ttk.Combobox(box, textvariable=self.status_var, state="readonly",
                           values=[ALL] + STATUSES, width=12)
        sta.grid(row=0, column=5, padx=(4, 16))
        sta.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        tk.Button(box, text="Clear Filters",
                  command=self.clear_filters).grid(row=0, column=6)

        self.result_label = tk.Label(self.root, font=("Arial", 10), fg="#555555")
        self.result_label.pack(anchor="w", padx=14)

    def build_table(self):
        frame = tk.Frame(self.root)
        frame.pack(fill="both", expand=True, padx=10, pady=(2, 10))

        self.table = ttk.Treeview(frame, columns=self.COLUMNS,
                                  show="headings", selectmode="browse")
        for c in self.COLUMNS:
            self.table.heading(c, text=c)
            self.table.column(c, width=135, anchor="center")
        self.table.column("ID", width=50)
        self.table.column("Score", width=60)

        for priority, color in PRIORITY_COLORS.items():
            self.table.tag_configure(priority, background=color)

        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self.table.bind("<Double-1>", lambda e: self.show_details())
        self.table.bind("<Delete>", lambda e: self.delete_complaint())

    # ------------------------------------------------------------ LOGIC
    @staticmethod
    def calculate(urgency, category):
        """Score = urgency x 2 + category weight (maximum 10)."""
        score = URGENCY[urgency] * 2 + CATEGORIES[category]
        if score >= 9:
            priority = "Critical"
        elif score >= 7:
            priority = "High"
        elif score >= 5:
            priority = "Medium"
        else:
            priority = "Low"
        return score, priority

    def clear_filters(self):
        self.search_var.set("")
        self.category_var.set(ALL)
        self.status_var.set(ALL)
        self.refresh()

    def selected_id(self):
        """Return the ID of the selected row, or None (with a warning)."""
        selected = self.table.selection()
        if not selected:
            messagebox.showwarning("Selection", "Select a complaint first")
            return None
        return int(selected[0])          # row iid is the complaint ID

    # ------------------------------------------------------------ DASHBOARD
    def refresh(self):
        try:
            rows = self.db.search(self.search_var.get(),
                                  self.category_var.get(),
                                  self.status_var.get())
            self.table.delete(*self.table.get_children())

            for r in rows:
                self.table.insert(
                    "", "end", iid=str(r[ID]), tags=(r[PRIORITY],),
                    values=(r[ID], r[NAME], r[LOCATION], r[CATEGORY],
                            r[SCORE], r[PRIORITY], r[STATUS], r[DATE]))

            pending, progress, resolved = self.db.status_counts()
            self.stats.config(text=f"Pending: {pending}  |  "
                                   f"In Progress: {progress}  |  "
                                   f"Resolved: {resolved}")

            total = self.db.total()
            if rows:
                self.result_label.config(
                    text=f"Showing {len(rows)} of {total} complaints")
            else:
                self.result_label.config(
                    text=f"No complaints match your search (0 of {total})")

        except sqlite3.Error as e:
            messagebox.showerror("Database Error", str(e))

    # ------------------------------------------------------------ REGISTER
    def form(self):
        w = tk.Toplevel(self.root)
        w.title("Register Complaint")
        w.geometry("400x480")
        w.grab_set()

        fields = {}
        for label in ("Name", "Location", "Description"):
            tk.Label(w, text=label).pack(pady=(8, 2))
            fields[label] = tk.Entry(w, width=40)
            fields[label].pack()

        tk.Label(w, text="Category").pack(pady=(8, 2))
        cat = ttk.Combobox(w, values=list(CATEGORIES), state="readonly")
        cat.pack()

        tk.Label(w, text="Urgency").pack(pady=(8, 2))
        urg = ttk.Combobox(w, values=list(URGENCY), state="readonly")
        urg.pack()

        def submit():
            name = fields["Name"].get().strip()
            location = fields["Location"].get().strip()
            desc = fields["Description"].get().strip()

            if not all([name, location, desc, cat.get(), urg.get()]):
                messagebox.showwarning("Error", "Complete all fields", parent=w)
                return
            if len(name) < 2 or len(location) < 2 or len(desc) < 5:
                messagebox.showwarning("Error", "Invalid information", parent=w)
                return

            score, priority = self.calculate(urg.get(), cat.get())
            date = datetime.now().strftime("%d-%m-%Y %I:%M:%S %p")

            data = (name, location.title(), cat.get(), desc, urg.get(),
                    score, priority, "Pending", date)

            try:
                self.db.add(data)
            except sqlite3.Error as e:
                messagebox.showerror("Database Error", str(e), parent=w)
                return

            messagebox.showinfo(
                "Success",
                f"Complaint Registered!\n\nPriority: {priority}"
                f"\nScore: {score}/10\nDate: {date}", parent=w)
            w.destroy()
            self.clear_filters()         # so the new complaint is visible

        def clear_form():
            """Empty every field and drop-down, then focus the first box."""
            for entry in fields.values():
                entry.delete(0, tk.END)
            cat.set("")
            urg.set("")
            fields["Name"].focus_set()

        buttons = tk.Frame(w)
        buttons.pack(pady=20)
        tk.Button(buttons, text="Submit Complaint", width=16,
                  command=submit).pack(side="left", padx=6)
        tk.Button(buttons, text="Clear", width=10,
                  command=clear_form).pack(side="left", padx=6)

    # ------------------------------------------------------------ DETAILS
    def show_details(self):
        cid = self.selected_id()
        if cid is None:
            return
        try:
            row = self.db.conn.execute(
                "SELECT * FROM complaints WHERE id=?", (cid,)).fetchone()
        except sqlite3.Error as e:
            messagebox.showerror("Database Error", str(e))
            return

        messagebox.showinfo(
            f"Complaint #{row[ID]}",
            f"Name: {row[NAME]}\n"
            f"Location: {row[LOCATION]}\n"
            f"Category: {row[CATEGORY]}\n"
            f"Urgency: {row[URGENCY_COL]}\n"
            f"Score: {row[SCORE]}/10  ({row[PRIORITY]} priority)\n"
            f"Status: {row[STATUS]}\n"
            f"Date: {row[DATE]}\n\n"
            f"Description:\n{row[DESC]}")

    # ------------------------------------------------------------ STATUS
    def update_status(self):
        cid = self.selected_id()
        if cid is None:
            return

        current = self.table.item(str(cid))["values"][6]

        w = tk.Toplevel(self.root)
        w.title("Update Status")
        w.geometry("250x150")
        w.grab_set()

        tk.Label(w, text=f"Complaint #{cid}").pack(pady=(12, 0))
        status = ttk.Combobox(w, values=STATUSES, state="readonly")
        status.set(current)
        status.pack(pady=12)

        def save():
            if not status.get():
                messagebox.showwarning("Error", "Select a status", parent=w)
                return
            try:
                self.db.update_status(cid, status.get())
            except sqlite3.Error as e:
                messagebox.showerror("Error", str(e), parent=w)
                return
            w.destroy()
            self.refresh()

        tk.Button(w, text="Save", command=save).pack()

    # ------------------------------------------------------------ DELETE
    def delete_complaint(self):
        cid = self.selected_id()
        if cid is None:
            return

        name, location = self.table.item(str(cid))["values"][1:3]
        if not messagebox.askyesno(
                "Confirm Delete",
                f"Delete complaint #{cid}?\n\n"
                f"Name: {name}\nLocation: {location}\n\n"
                "This cannot be undone."):
            return

        try:
            self.db.delete(cid)
        except sqlite3.Error as e:
            messagebox.showerror("Database Error", str(e))
            return

        self.refresh()
        messagebox.showinfo("Deleted", f"Complaint #{cid} has been deleted.")

    # ------------------------------------------------------------ EXIT
    def on_close(self):
        self.db.close()
        self.root.destroy()


# ---------------------------------------------------------------- MAIN
if __name__ == "__main__":
    root = tk.Tk()
    ComplaintPulse(root)
    root.mainloop()
