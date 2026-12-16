import sqlite3
import tkinter as tk
from tkinter import messagebox, ttk

from .models import CATEGORIES, STATUSES, Ticket
from .service import HelpdeskService, TicketError


def configure_styles(window: tk.Misc) -> None:
    style = ttk.Style(window)
    style.configure("Heading.TLabel", font=("TkDefaultFont", 16, "bold"))
    style.configure("Treeview", rowheight=28)


class IntakeWindow:
    def __init__(self, window: tk.Tk | tk.Toplevel, service: HelpdeskService):
        self.window = window
        self.service = service
        configure_styles(window)
        window.title("ITサポート｜受付")
        window.geometry("580x400")
        window.minsize(400, 330)

        frame = ttk.Frame(window, padding=16)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(3, weight=1)
        ttk.Label(frame, text="問い合わせ登録", style="Heading.TLabel").grid(
            row=0, columnspan=2, sticky="w", pady=(0, 14)
        )
        ttk.Label(frame, text="件名").grid(row=1, column=0, sticky="w", padx=(0, 12))
        self.title_entry = ttk.Entry(frame)
        self.title_entry.grid(row=1, column=1, sticky="ew", pady=4)
        ttk.Label(frame, text="カテゴリー").grid(row=2, column=0, sticky="w")
        self.category = ttk.Combobox(frame, values=CATEGORIES, state="readonly")
        self.category.grid(row=2, column=1, sticky="ew", pady=4)
        ttk.Label(frame, text="内容").grid(row=3, column=0, sticky="nw", pady=4)
        self.description = tk.Text(frame, height=7, width=1, wrap="word",
                                   font="TkDefaultFont", padx=6, pady=6)
        self.description.grid(row=3, column=1, sticky="nsew", pady=4)
        ttk.Button(frame, text="登録", command=self.submit).grid(
            row=4, column=1, sticky="e", pady=(12, 4)
        )
        self.feedback = tk.StringVar()
        ttk.Label(frame, textvariable=self.feedback, wraplength=340).grid(
            row=5, column=1, sticky="w"
        )
        self.title_entry.focus_set()

    def submit(self) -> None:
        self.feedback.set("")
        try:
            ticket_id = self.service.create_ticket(
                self.title_entry.get(),
                self.description.get("1.0", "end-1c"),
                self.category.get(),
            )
        except TicketError as error:
            self.feedback.set(str(error))
            return
        except sqlite3.Error:
            self.feedback.set("登録できませんでした。時間をおいて再度お試しください。")
            return

        self.title_entry.delete(0, "end")
        self.description.delete("1.0", "end")
        self.category.set("")
        self.feedback.set(f"問い合わせを登録しました。受付番号 {ticket_id}")
        self.title_entry.focus_set()


class StaffWindow:
    def __init__(self, window: tk.Tk, service: HelpdeskService):
        self.window = window
        self.service = service
        self.tickets: dict[str, Ticket] = {}

        window.title("ITサポート｜担当者")
        window.geometry("1100x620")
        window.minsize(850, 470)
        configure_styles(window)

        frame = ttk.Frame(window, padding=16)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=2, minsize=400)
        frame.columnconfigure(1, weight=3, minsize=360)
        frame.rowconfigure(2, weight=1)
        ttk.Label(frame, text="問い合わせ管理", style="Heading.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        buttons = ttk.Frame(frame)
        buttons.grid(row=0, column=1, sticky="e")
        ttk.Button(buttons, text="新規登録", command=self.open_intake).pack(side="left")
        ttk.Button(buttons, text="一覧を更新", command=self.refresh).pack(
            side="left", padx=(6, 0)
        )
        self.summary = tk.StringVar()
        ttk.Label(frame, textvariable=self.summary).grid(
            row=1, columnspan=2, sticky="w", pady=(6, 14)
        )
        self.build_list(frame)
        self.build_details(frame)
        self.refresh()

    def build_list(self, frame: ttk.Frame) -> None:
        panel = ttk.LabelFrame(frame, text="問い合わせ一覧", padding=8)
        panel.grid(row=2, column=0, sticky="nsew", padx=(0, 12))
        panel.rowconfigure(0, weight=1)
        panel.columnconfigure(0, weight=1)
        columns = ("id", "title", "category", "status", "created_at")
        self.table = ttk.Treeview(panel, columns=columns, show="headings", selectmode="browse")
        for key, label, width in zip(
            columns,
            ("番号", "件名", "カテゴリー", "状態", "登録日"),
            (45, 155, 85, 72, 95),
        ):
            self.table.heading(key, text=label)
            self.table.column(key, width=width, minwidth=width, stretch=key == "title")
        self.table.grid(row=0, column=0, sticky="nsew")
        self.empty_state = ttk.Frame(panel)
        self.empty_state.grid(row=0, column=0, sticky="nsew")
        self.empty_state.columnconfigure(0, weight=1)
        self.empty_state.rowconfigure(0, weight=1)
        empty_message = ttk.Frame(self.empty_state)
        empty_message.grid(row=0, column=0)
        ttk.Label(empty_message, text="問い合わせは0件です。", style="Heading.TLabel").pack(pady=(0, 8))
        ttk.Label(empty_message, text="新規登録から問い合わせを追加してください。").pack(pady=(0, 12))
        ttk.Button(empty_message, text="新規登録", command=self.open_intake).pack()
        self.vertical_scrollbar = ttk.Scrollbar(panel, orient="vertical", command=self.table.yview)
        self.vertical_scrollbar.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=self.vertical_scrollbar.set)
        self.horizontal_scrollbar = ttk.Scrollbar(panel, orient="horizontal", command=self.table.xview)
        self.horizontal_scrollbar.grid(row=1, column=0, sticky="ew")
        self.table.configure(xscrollcommand=self.horizontal_scrollbar.set)
        self.table.bind("<<TreeviewSelect>>", self.show_selection)

    def build_details(self, frame: ttk.Frame) -> None:
        panel = ttk.LabelFrame(frame, text="問い合わせ詳細", padding=8)
        panel.grid(row=2, column=1, sticky="nsew")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(2, weight=1)
        self.detail_title = tk.StringVar()
        self.metadata = tk.StringVar()
        self.detail_title_label = ttk.Label(panel, textvariable=self.detail_title)
        self.detail_title_label.grid(
            row=0, columnspan=2, sticky="ew", pady=(0, 6)
        )
        ttk.Label(panel, textvariable=self.metadata, justify="left").grid(
            row=1, columnspan=2, sticky="w", pady=(0, 8)
        )
        self.detail_text = tk.Text(panel, height=5, width=1, wrap="word",
                                   font="TkDefaultFont", state="disabled", padx=6, pady=6)
        self.detail_text.grid(row=2, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(panel, orient="vertical", command=self.detail_text.yview)
        scrollbar.grid(row=2, column=1, sticky="ns")
        self.detail_text.configure(yscrollcommand=scrollbar.set)
        panel.bind("<Configure>", self.update_detail_title_wraplength)

        controls = ttk.Frame(panel)
        controls.grid(row=3, columnspan=2, sticky="ew", pady=(12, 4))
        self.status_choice = ttk.Combobox(controls, values=STATUSES, width=9)
        self.status_choice.pack(side="left")
        self.status_button = ttk.Button(controls, text="状態を保存", command=self.save_status)
        self.status_button.pack(side="left", padx=(6, 0))

    def update_detail_title_wraplength(self, event: tk.Event) -> None:
        available_width = max(200, event.width - 32)
        self.detail_title_label.configure(wraplength=available_width)

    def open_intake(self) -> None:
        dialog = tk.Toplevel(self.window)
        dialog.transient(self.window)
        IntakeWindow(dialog, self.service)
        dialog.protocol("WM_DELETE_WINDOW", lambda: self.close_intake(dialog))

    def close_intake(self, dialog: tk.Toplevel) -> None:
        dialog.destroy()
        self.refresh()

    def refresh(self) -> None:
        try:
            tickets = self.service.list_tickets()
        except sqlite3.Error:
            messagebox.showerror("取得エラー", "一覧を取得できませんでした。", parent=self.window)
            return

        previous = self.table.selection()
        self.tickets = {str(ticket.id): ticket for ticket in tickets}
        self.table.delete(*self.table.get_children())
        for key, ticket in self.tickets.items():
            self.table.insert("", "end", iid=key, values=(
                ticket.id, ticket.title, ticket.category, ticket.status, ticket.created_at
            ))
        counts = self.service.status_counts(tickets)
        breakdown = "　".join(f"{status} {count} 件" for status, count in counts.items())
        self.summary.set(f"全 {len(tickets)} 件　｜　{breakdown}")

        if self.tickets:
            self.empty_state.grid_remove()
            self.table.grid(row=0, column=0, sticky="nsew")
            self.vertical_scrollbar.grid(row=0, column=1, sticky="ns")
            self.horizontal_scrollbar.grid(row=1, column=0, sticky="ew")
            key = previous[0] if previous and previous[0] in self.tickets else next(iter(self.tickets))
            self.table.selection_set(key)
            self.table.focus(key)
            self.table.see(key)
        else:
            self.table.grid_remove()
            self.vertical_scrollbar.grid_remove()
            self.horizontal_scrollbar.grid_remove()
            self.empty_state.grid(row=0, column=0, sticky="nsew")
        self.show_selection()

    def selected_ticket(self) -> Ticket | None:
        selection = self.table.selection()
        return self.tickets.get(selection[0]) if selection else None

    def show_selection(self, event=None) -> None:
        ticket = self.selected_ticket()
        self.detail_text.configure(state="normal")
        self.detail_text.delete("1.0", "end")
        if ticket is None:
            self.detail_title.set("問い合わせがありません。")
            self.metadata.set("")
            self.status_choice.set("")
            self.status_choice.configure(state="disabled")
            self.status_button.configure(state="disabled")
        else:
            self.detail_title.set(f"受付番号 {ticket.id}　{ticket.title}")
            self.metadata.set(
                f"カテゴリー　{ticket.category}\n状態　{ticket.status}\n"
                f"登録日　{ticket.created_at}\n完了日　{ticket.closed_at or '—'}"
            )
            self.detail_text.insert("1.0", ticket.description)
            self.status_choice.configure(state="readonly")
            self.status_choice.set(ticket.status)
            self.status_button.configure(state="normal")
        self.detail_text.configure(state="disabled")

    def save_status(self) -> None:
        ticket = self.selected_ticket()
        if ticket is None:
            return

        try:
            self.service.change_status(ticket, self.status_choice.get())
        except TicketError as error:
            messagebox.showerror("変更エラー", str(error), parent=self.window)
        except sqlite3.Error:
            messagebox.showerror("変更エラー", "状態を保存できませんでした。", parent=self.window)
        self.refresh()
