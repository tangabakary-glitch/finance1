"""GestionFinance+  —  Gère • Épargne • Réalise
Application 100 % locale : Python + SQLite3 + Flet 1.0.0
"""

import hashlib
import os
import secrets
import sqlite3
from datetime import date, datetime

import flet as ft
import flet_charts as fch

# ───────────────────────── Thème ─────────────────────────
BG = "#0A1120"
CARD = "#131C31"
CARD2 = "#1B2744"
NAV = "#0E1627"
LINE = "#22304F"
GREEN = "#22C55E"
GREEN_D = "#15803D"
GREEN_L = "#4ADE80"
RED = "#EF4444"
BLUE = "#3B82F6"
ORANGE = "#F59E0B"
PURPLE = "#A855F7"
TEAL = "#14B8A6"
WHITE = "#FFFFFF"
MUTED = "#94A3B8"
LIGHT = "#F1F5F9"
DARK_TXT = "#1E293B"

CAT_DEP = {
    "Alimentation": (ft.Icons.SHOPPING_CART, RED),
    "Logement": (ft.Icons.HOME, BLUE),
    "Transport": (ft.Icons.DIRECTIONS_BUS, GREEN),
    "Électricité": (ft.Icons.LIGHTBULB, RED),
    "Communication": (ft.Icons.PHONE_ANDROID, BLUE),
    "Santé": (ft.Icons.FAVORITE, TEAL),
    "Éducation": (ft.Icons.SCHOOL, ORANGE),
    "Loisirs": (ft.Icons.SPORTS_ESPORTS, PURPLE),
    "Autres": (ft.Icons.MORE_HORIZ, PURPLE),
}
CAT_REV = {
    "Salaire": (ft.Icons.ARROW_DOWNWARD, GREEN),
    "Activités": (ft.Icons.WORK, BLUE),
    "Aide familiale": (ft.Icons.CARD_GIFTCARD, TEAL),
    "Autres": (ft.Icons.MORE_HORIZ, ORANGE),
}
PERIODS = {"Ce mois": 0, "3 mois": 2, "1 an": 11}

TF = dict(
    filled=True,
    bgcolor=CARD2,
    border_radius=12,
    border_color="#4B5C80",
    border_width=1,
    focused_border_color=GREEN,
    focused_border_width=2,
    color=WHITE,
    label_style=ft.TextStyle(color=MUTED),
)


# ───────────────────────── Utilitaires ─────────────────────────
def money(n) -> str:
    return f"{int(n):,}".replace(",", "\u202f") + "\u00a0FCFA"


def parse_amount(s):
    digits = "".join(ch for ch in (s or "") if ch.isdigit())
    return int(digits) if digits else 0


def parse_date(s):
    try:
        return datetime.strptime((s or "").strip(), "%d/%m/%Y").date().isoformat()
    except ValueError:
        return None


def show_date(iso) -> str:
    return datetime.fromisoformat(iso).strftime("%d/%m/%Y")


def month_start(back=0) -> str:
    t = date.today()
    y, m = t.year, t.month - back
    while m <= 0:
        m += 12
        y -= 1
    return date(y, m, 1).isoformat()


def txt(v, size=14, color=WHITE, bold=False, **kw):
    return ft.Text(
        str(v),
        size=size,
        color=color,
        weight=ft.FontWeight.BOLD if bold else ft.FontWeight.NORMAL,
        **kw,
    )


def circle(icon, color, size=44, fg=WHITE):
    return ft.Container(
        width=size,
        height=size,
        border_radius=size / 2,
        bgcolor=color,
        alignment=ft.Alignment.CENTER,
        content=ft.Icon(icon, color=fg, size=size * 0.5),
    )


def card(content, bg=CARD, padding=14, radius=16, **kw):
    return ft.Container(
        content=content, bgcolor=bg, padding=padding, border_radius=radius, **kw
    )


def bar(value, color=GREEN, h=6):
    return ft.Container(
        border_radius=4,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        content=ft.ProgressBar(
            value=max(0.0, min(1.0, value)),
            color=color,
            bgcolor="#2A3652",
            bar_height=h,
        ),
    )


def pill(label, on_click, icon=None, outlined=False, height=52):
    fg = GREEN_L if outlined else "#052E16"
    row = []
    if icon:
        row.append(ft.Icon(icon, color=fg, size=20))
    row.append(txt(label, 16, fg, True))
    return ft.Container(
        height=height,
        border_radius=height / 2,
        bgcolor=None if outlined else GREEN,
        border=ft.Border.all(2, GREEN) if outlined else None,
        alignment=ft.Alignment.CENTER,
        content=ft.Row(row, alignment=ft.MainAxisAlignment.CENTER, spacing=8),
        on_click=on_click,
        ink=True,
    )


def chip_row(options, value, on_change):
    """Rangée de puces à sélection unique."""
    row = ft.Row(spacing=8, run_spacing=8, expand=True, scroll=ft.ScrollMode.AUTO)
    state = {"v": value}

    def build():
        row.controls = [
            ft.Container(
                content=txt(o, 12, WHITE if o == state["v"] else MUTED, True),
                bgcolor=GREEN_D if o == state["v"] else CARD2,
                padding=ft.Padding.symmetric(horizontal=14, vertical=8),
                border_radius=20,
                on_click=lambda e, o=o: pick(o),
            )
            for o in options
        ]

    def pick(o):
        state["v"] = o
        build()
        row.update()
        on_change(o)

    build()
    return row


def top_with_other(items, n=3):
    """items = [(categorie, somme)] triés. Retourne au plus n catégories + 'Autres'."""
    named = [i for i in items if i[0] != "Autres"]
    other = sum(v for c, v in items if c == "Autres")
    head = named[:n]
    other += sum(v for _, v in named[n:])
    if other:
        head.append(("Autres", other))
    return head


# ───────────────────────── Base de données ─────────────────────────
def db_path() -> str:
    base = os.getenv("FLET_APP_STORAGE_DATA") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "storage"
    )
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "gestionfinance.db")


class Database:
    def __init__(self):
        self.conn = sqlite3.connect(db_path(), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                salt TEXT NOT NULL,
                pwd TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS transactions(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                type TEXT NOT NULL CHECK(type IN ('revenu','depense')),
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                amount INTEGER NOT NULL CHECK(amount > 0),
                date TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_tx_user_date ON transactions(user_id, date);
            CREATE TABLE IF NOT EXISTS debts(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                person TEXT NOT NULL,
                kind TEXT NOT NULL CHECK(kind IN ('je_dois','on_me_doit')),
                total INTEGER NOT NULL CHECK(total > 0),
                paid INTEGER NOT NULL DEFAULT 0,
                due_date TEXT
            );
            CREATE TABLE IF NOT EXISTS goals(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                target INTEGER NOT NULL CHECK(target > 0),
                saved INTEGER NOT NULL DEFAULT 0,
                deadline TEXT
            );
            CREATE TABLE IF NOT EXISTS settings(
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                PRIMARY KEY(user_id, key)
            );
            """)
        self.conn.commit()

    # -- bas niveau
    def q(self, sql, args=()):
        return self.conn.execute(sql, args).fetchall()

    def x(self, sql, args=()):
        cur = self.conn.execute(sql, args)
        self.conn.commit()
        return cur.lastrowid

    # -- comptes
    @staticmethod
    def _hash(pwd, salt):
        return hashlib.sha256((salt + pwd).encode()).hexdigest()

    def create_user(self, name, pwd):
        salt = secrets.token_hex(8)
        try:
            return self.x(
                "INSERT INTO users(name, salt, pwd) VALUES(?,?,?)",
                (name, salt, self._hash(pwd, salt)),
            )
        except sqlite3.IntegrityError:
            return None

    def login(self, name, pwd):
        rows = self.q("SELECT * FROM users WHERE name = ?", (name,))
        if rows and rows[0]["pwd"] == self._hash(pwd, rows[0]["salt"]):
            return rows[0]["id"], rows[0]["name"]
        return None

    # -- paramètres
    def get_setting(self, uid, key, default="1"):
        r = self.q("SELECT value FROM settings WHERE user_id=? AND key=?", (uid, key))
        return r[0]["value"] if r else default

    def set_setting(self, uid, key, value):
        self.x(
            "INSERT INTO settings(user_id,key,value) VALUES(?,?,?) "
            "ON CONFLICT(user_id,key) DO UPDATE SET value=excluded.value",
            (uid, key, str(value)),
        )

    # -- transactions
    def add_tx(self, uid, kind, title, cat, amount, iso):
        self.x(
            "INSERT INTO transactions(user_id,type,title,category,amount,date) VALUES(?,?,?,?,?,?)",
            (uid, kind, title, cat, amount, iso),
        )

    def del_tx(self, tid):
        self.x("DELETE FROM transactions WHERE id=?", (tid,))

    def transactions(self, uid, kind=None, search=""):
        sql, args = "SELECT * FROM transactions WHERE user_id=?", [uid]
        if kind:
            sql += " AND type=?"
            args.append(kind)
        if search:
            sql += " AND (title LIKE ? OR category LIKE ?)"
            args += [f"%{search}%", f"%{search}%"]
        sql += " ORDER BY date DESC, id DESC"
        return [dict(r) for r in self.q(sql, args)]

    def totals(self, uid, start=None):
        sql, args = (
            "SELECT type, COALESCE(SUM(amount),0) s FROM transactions WHERE user_id=?",
            [uid],
        )
        if start:
            sql += " AND date>=?"
            args.append(start)
        sql += " GROUP BY type"
        out = {"revenu": 0, "depense": 0}
        for r in self.q(sql, args):
            out[r["type"]] = r["s"]
        return out

    def by_category(self, uid, kind, start):
        rows = self.q(
            "SELECT category, SUM(amount) s FROM transactions "
            "WHERE user_id=? AND type=? AND date>=? GROUP BY category ORDER BY s DESC",
            (uid, kind, start),
        )
        return [(r["category"], r["s"]) for r in rows]

    # -- dettes
    def debts(self, uid):
        return [
            dict(r)
            for r in self.q(
                "SELECT * FROM debts WHERE user_id=? ORDER BY (paid>=total), due_date IS NULL, due_date",
                (uid,),
            )
        ]

    def add_debt(self, uid, person, kind, total, due):
        self.x(
            "INSERT INTO debts(user_id,person,kind,total,due_date) VALUES(?,?,?,?,?)",
            (uid, person, kind, total, due),
        )

    def pay_debt(self, did, amount):
        self.x("UPDATE debts SET paid = MIN(total, paid + ?) WHERE id=?", (amount, did))

    def del_debt(self, did):
        self.x("DELETE FROM debts WHERE id=?", (did,))

    # -- objectifs
    def goals(self, uid):
        return [
            dict(r)
            for r in self.q(
                "SELECT * FROM goals WHERE user_id=? ORDER BY id DESC", (uid,)
            )
        ]

    def goals_totals(self, uid):
        r = self.q(
            "SELECT COALESCE(SUM(saved),0) s, COALESCE(SUM(target),0) t FROM goals WHERE user_id=?",
            (uid,),
        )[0]
        return r["s"], r["t"]

    def add_goal(self, uid, name, target, deadline):
        self.x(
            "INSERT INTO goals(user_id,name,target,deadline) VALUES(?,?,?,?)",
            (uid, name, target, deadline),
        )

    def contribute(self, gid, amount):
        self.x(
            "UPDATE goals SET saved = MIN(target, saved + ?) WHERE id=?", (amount, gid)
        )

    def del_goal(self, gid):
        self.x("DELETE FROM goals WHERE id=?", (gid,))

    def reset(self, uid):
        for t in ("transactions", "debts", "goals"):
            self.x(f"DELETE FROM {t} WHERE user_id=?", (uid,))


# ───────────────────────── Application ─────────────────────────
class App:
    def __init__(self, page: ft.Page):
        self.page = page
        self.db = Database()
        self.uid = None
        self.name = ""
        self.screen = "welcome"
        self.filter = "Toutes"
        self.search = ""
        self.period = "Ce mois"
        self.form_data = None
        self.form_back = "home"
        self.banner = ft.Container(visible=False)

        page.title = "GestionFinance+"
        page.theme_mode = ft.ThemeMode.DARK
        page.bgcolor = BG
        page.padding = 0
        try:
            page.window.width = 400
            page.window.height = 690
        except Exception:
            pass
        self.render()

    # ---------- navigation / rendu ----------
    def go(self, screen):
        self.screen = screen
        self.render()

    def render(self):
        views = {
            "welcome": self.v_welcome,
            "login": lambda: self.v_auth("login"),
            "signup": lambda: self.v_auth("signup"),
            "home": self.v_home,
            "tx": self.v_tx,
            "reports": self.v_reports,
            "profile": self.v_profile,
            "debts": self.v_debts,
            "goals": self.v_goals,
            "settings": self.v_settings,
            "form": self.v_form,
        }
        parts = [
            ft.Container(
                content=views[self.screen](),
                expand=True,
                padding=ft.Padding.symmetric(horizontal=16, vertical=10),
            )
        ]
        if self.screen in ("home", "tx", "reports", "profile"):
            parts.append(self.nav())
        self.banner = ft.Container(
            visible=False, padding=ft.Padding.symmetric(horizontal=16, vertical=4)
        )
        parts.insert(0, self.banner)
        self.page.clean()
        self.page.add(
            ft.SafeArea(expand=True, content=ft.Column(parts, spacing=0, expand=True))
        )

    def nav(self):
        items = [
            ("home", "Accueil", ft.Icons.HOME),
            ("tx", "Transactions", ft.Icons.RECEIPT_LONG),
            ("reports", "Rapports", ft.Icons.BAR_CHART),
            ("profile", "Profil", ft.Icons.PERSON),
        ]
        cells = []
        for key, label, icon in items:
            active = self.screen == key
            c = GREEN_L if active else MUTED
            cells.append(
                ft.Container(
                    expand=True,
                    padding=ft.Padding.symmetric(vertical=8),
                    on_click=lambda e, k=key: self.go(k),
                    content=ft.Column(
                        [ft.Icon(icon, color=c, size=24), txt(label, 11, c, active)],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=2,
                    ),
                )
            )
        return ft.Container(
            content=ft.Row(cells, spacing=0),
            bgcolor=NAV,
            border=ft.Border.only(top=ft.BorderSide(1, LINE)),
        )

    def header(self, title, back="profile", action=None):
        return ft.Row(
            [
                ft.IconButton(
                    icon=ft.Icons.ARROW_BACK,
                    icon_color=WHITE,
                    on_click=lambda e: self.go(back),
                ),
                ft.Container(
                    content=txt(title, 20, WHITE, True),
                    expand=True,
                    alignment=ft.Alignment.CENTER,
                ),
                action or ft.Container(width=48),
            ]
        )

    def tabs(self, options, current, on_pick):
        return ft.Row(
            [
                ft.Container(
                    expand=True,
                    height=40,
                    border_radius=20,
                    bgcolor=GREEN if o == current else CARD2,
                    alignment=ft.Alignment.CENTER,
                    content=txt(o, 13, "#052E16" if o == current else WHITE, True),
                    on_click=lambda e, o=o: on_pick(o),
                )
                for o in options
            ],
            spacing=8,
        )

    # ---------- messages / formulaires plein écran ----------
    def toast(self, msg, error=False):
        self.banner.content = ft.Container(
            bgcolor=RED if error else GREEN_D,
            border_radius=12,
            padding=12,
            on_click=lambda e: self.hide_banner(),
            content=ft.Row(
                [
                    ft.Icon(
                        ft.Icons.ERROR_OUTLINE if error else ft.Icons.CHECK_CIRCLE,
                        color=WHITE,
                        size=20,
                    ),
                    ft.Container(content=txt(msg, 14, WHITE, True), expand=True),
                ],
                spacing=10,
            ),
        )
        self.banner.visible = True
        self.banner.update()

    def hide_banner(self):
        self.banner.visible = False
        self.banner.update()

    def close_form(self):
        self.screen = self.form_back

    def dialog(self, title, fields, on_save, save_label="Enregistrer"):
        """Ouvre un écran de formulaire (remplace les AlertDialog)."""
        if self.screen != "form":
            self.form_back = self.screen
        self.form_data = dict(
            title=title, fields=fields, on_save=on_save, label=save_label
        )
        self.go("form")

    def confirm(self, title, message, on_yes):
        def yes(e):
            self.close_form()
            on_yes()

        self.dialog(title, [txt(message, 15, MUTED)], yes, "Confirmer")

    def done(self, msg):
        self.close_form()
        self.render()
        self.toast(msg)

    def v_form(self):
        f = self.form_data

        def cancel(e):
            self.close_form()
            self.render()

        buttons = [pill(f["label"], f["on_save"], height=50)] if f["on_save"] else []
        buttons.append(
            pill(
                "Annuler" if f["on_save"] else "Fermer",
                cancel,
                outlined=True,
                height=50,
            )
        )
        return ft.Column(
            [
                self.header(f["title"], self.form_back),
                ft.Column(
                    [
                        card(ft.Column(f["fields"], spacing=14), CARD, padding=16),
                        *buttons,
                    ],
                    spacing=14,
                    scroll=ft.ScrollMode.AUTO,
                    expand=True,
                ),
            ],
            spacing=10,
            expand=True,
        )

    # ---------- écran d'accueil (connexion) ----------
    def logo(self, size=110):
        return ft.Container(
            width=size,
            height=size,
            border_radius=size * 0.24,
            gradient=ft.LinearGradient(
                begin=ft.Alignment.TOP_LEFT,
                end=ft.Alignment.BOTTOM_RIGHT,
                colors=[GREEN_L, GREEN_D],
            ),
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(
                ft.Icons.ACCOUNT_BALANCE_WALLET, size=size * 0.55, color=WHITE
            ),
        )

    def brand(self, size=32):
        return ft.Row(
            [txt("Gestion", size, WHITE, True), txt("Finance+", size, GREEN_L, True)],
            spacing=0,
            alignment=ft.MainAxisAlignment.CENTER,
        )

    def v_welcome(self):
        return ft.Column(
            [
                ft.Container(height=10),
                self.logo(120),
                self.brand(34),
                txt("Gère  •  Épargne  •  Réalise", 15, WHITE),
                ft.Container(height=6),
                txt(
                    "Prenez le contrôle\nde vos finances !",
                    17,
                    WHITE,
                    italic=True,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon(ft.Icons.BAR_CHART, color=GREEN, size=70),
                            ft.Icon(ft.Icons.TRENDING_UP, color=GREEN_L, size=100),
                            ft.Icon(ft.Icons.SAVINGS, color=ORANGE, size=70),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                    ),
                    padding=ft.Padding.symmetric(vertical=10),
                ),
                pill(
                    "Se connecter", lambda e: self.go("login"), ft.Icons.ARROW_FORWARD
                ),
                pill("Créer un compte", lambda e: self.go("signup"), outlined=True),
                ft.Row(
                    [
                        txt("100% Local", 12, WHITE),
                        txt("|", 12, MUTED),
                        txt("Hors ligne possible", 12, WHITE),
                        ft.Icon(ft.Icons.WIFI_OFF, color=GREEN_L, size=16),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=8,
                ),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    def v_auth(self, mode):
        name = ft.TextField(label="Nom d'utilisateur", **TF, width=float("inf"))
        pwd = ft.TextField(
            label="Code secret (4 caractères min.)",
            password=True,
            can_reveal_password=True,
            **TF,
            width=float("inf"),
        )
        pwd2 = ft.TextField(
            label="Confirmer le code secret",
            password=True,
            can_reveal_password=True,
            **TF,
            width=float("inf"),
        )

        def submit(e):
            n, p = name.value.strip(), pwd.value or ""
            if mode == "signup":
                if len(n) < 2 or len(p) < 4:
                    return self.toast("Nom (2+) et code secret (4+) requis", True)
                if p != pwd2.value:
                    return self.toast("Les codes secrets ne correspondent pas", True)
                uid = self.db.create_user(n, p)
                if not uid:
                    return self.toast("Ce nom d'utilisateur existe déjà", True)
                self.uid, self.name = uid, n
            else:
                res = self.db.login(n, p)
                if not res:
                    return self.toast("Identifiants incorrects", True)
                self.uid, self.name = res
            self.go("home")

        fields = [name, pwd] + ([pwd2] if mode == "signup" else [])
        return ft.Column(
            [
                ft.Row(
                    [
                        ft.IconButton(
                            icon=ft.Icons.ARROW_BACK,
                            icon_color=WHITE,
                            on_click=lambda e: self.go("welcome"),
                        )
                    ]
                ),
                ft.Container(height=10),
                ft.Row([self.logo(80)], alignment=ft.MainAxisAlignment.CENTER),
                self.brand(28),
                txt(
                    (
                        "Créer un compte"
                        if mode == "signup"
                        else "Content de vous revoir !"
                    ),
                    16,
                    MUTED,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Container(height=6),
                *fields,
                ft.Container(height=6),
                pill(
                    "Créer mon compte" if mode == "signup" else "Se connecter",
                    submit,
                    ft.Icons.ARROW_FORWARD,
                ),
                txt(
                    "Vos données restent uniquement sur ce téléphone.",
                    12,
                    MUTED,
                    text_align=ft.TextAlign.CENTER,
                ),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    # ---------- notifications ----------
    def alerts(self):
        out, today = [], date.today()
        for r in self.db.debts(self.uid):
            if r["paid"] >= r["total"] or not r["due_date"]:
                continue
            rest = money(r["total"] - r["paid"])
            delta = (date.fromisoformat(r["due_date"]) - today).days
            if delta < 0:
                out.append(
                    (ft.Icons.WARNING_AMBER, RED, f"En retard : {r['person']} ({rest})")
                )
            elif delta <= 7:
                out.append(
                    (
                        ft.Icons.SCHEDULE,
                        ORANGE,
                        f"Échéance dans {delta} j : {r['person']} ({rest})",
                    )
                )
        for g in self.db.goals(self.uid):
            if g["saved"] >= g["target"]:
                out.append(
                    (ft.Icons.EMOJI_EVENTS, GREEN, f"Objectif atteint : {g['name']} 🎉")
                )
        return out

    def dlg_alerts(self):
        items = self.alerts()
        body = (
            [
                ft.Row(
                    [
                        ft.Icon(i, color=c, size=22),
                        ft.Container(content=txt(t, 14), expand=True),
                    ],
                    spacing=10,
                )
                for i, c, t in items
            ]
            if items
            else [txt("Aucune notification.", 14, MUTED)]
        )
        self.dialog("Notifications", body, None)

    # ---------- accueil ----------
    def v_home(self):
        d, uid = self.db, self.uid
        allt, mon = d.totals(uid), d.totals(uid, month_start())
        balance = allt["revenu"] - allt["depense"]
        net = mon["revenu"] - mon["depense"]
        start_bal = balance - net
        if start_bal:
            pct = net / abs(start_bal) * 100
        else:
            pct = 100.0 if net > 0 else 0.0
        saved, target = d.goals_totals(uid)
        sp = int(saved * 100 / target) if target else 0
        hide = d.get_setting(uid, "hide", "0") == "1"
        notifs = d.get_setting(uid, "notifs", "1") == "1"
        n_alerts = len(self.alerts()) if notifs else 0

        def toggle_eye(e):
            d.set_setting(uid, "hide", "0" if hide else "1")
            self.render()

        bell = ft.Stack(
            width=48,
            height=48,
            controls=[
                ft.IconButton(
                    icon=ft.Icons.NOTIFICATIONS_NONE,
                    icon_color=WHITE,
                    icon_size=28,
                    on_click=lambda e: self.dlg_alerts(),
                ),
                *(
                    [
                        ft.Container(
                            right=4,
                            top=4,
                            width=18,
                            height=18,
                            border_radius=9,
                            bgcolor=RED,
                            alignment=ft.Alignment.CENTER,
                            content=txt(n_alerts, 10, WHITE, True),
                        )
                    ]
                    if n_alerts
                    else []
                ),
            ],
        )

        top = ft.Row(
            [
                circle(ft.Icons.PERSON, "#475569", 46),
                ft.Column(
                    [
                        txt("Bonjour,", 14, MUTED),
                        txt(f"{self.name} 👋", 18, WHITE, True),
                    ],
                    spacing=0,
                    expand=True,
                ),
                bell,
            ],
            spacing=12,
        )

        sign = "+" if pct >= 0 else ""
        delta = ft.Container(
            content=ft.Row(
                [
                    ft.Icon(
                        ft.Icons.ARROW_UPWARD if pct >= 0 else ft.Icons.ARROW_DOWNWARD,
                        color=WHITE,
                        size=14,
                    ),
                    txt(f"{sign}{pct:.0f}%", 12, WHITE, True),
                ],
                spacing=2,
                tight=True,
            ),
            bgcolor="#33000000",
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
            border_radius=14,
        )
        balance_card = ft.Container(
            border_radius=18,
            padding=16,
            gradient=ft.LinearGradient(
                begin=ft.Alignment.CENTER_LEFT,
                end=ft.Alignment.CENTER_RIGHT,
                colors=[GREEN_D, GREEN],
            ),
            content=ft.Row(
                [
                    ft.Column(
                        [
                            ft.Row(
                                [
                                    txt("Solde actuel", 15, WHITE, True),
                                    ft.IconButton(
                                        icon=(
                                            ft.Icons.VISIBILITY_OFF
                                            if hide
                                            else ft.Icons.VISIBILITY
                                        ),
                                        icon_color=WHITE,
                                        icon_size=20,
                                        on_click=toggle_eye,
                                    ),
                                ],
                                spacing=0,
                            ),
                            txt(
                                "••••••  FCFA" if hide else money(balance),
                                26,
                                WHITE,
                                True,
                            ),
                            delta,
                        ],
                        spacing=4,
                        expand=True,
                    ),
                    ft.Icon(ft.Icons.ACCOUNT_BALANCE_WALLET, color="#BBF7D0", size=64),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

        def summary(label, value, icon, color, circ):
            return card(
                ft.Row(
                    [
                        circle(icon, circ, 38),
                        ft.Column(
                            [txt(label, 12, MUTED), txt(money(value), 14, WHITE, True)],
                            spacing=2,
                            expand=True,
                        ),
                    ],
                    spacing=8,
                ),
                CARD2,
                expand=True,
            )

        saving = ft.Container(
            bgcolor=LIGHT,
            border_radius=16,
            padding=14,
            on_click=lambda e: self.go("goals"),
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.SAVINGS, color="#F472B6", size=48),
                    ft.Column(
                        [
                            txt("Épargne", 14, DARK_TXT, True),
                            txt(money(saved), 20, DARK_TXT, True),
                            bar(sp / 100, GREEN),
                        ],
                        spacing=4,
                        expand=True,
                    ),
                    txt(f"{sp}%", 14, DARK_TXT, True),
                ],
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

        def tile(label, icon, color, fn):
            return ft.Container(
                expand=True,
                height=96,
                bgcolor=LIGHT,
                border_radius=14,
                padding=6,
                on_click=fn,
                ink=True,
                content=ft.Column(
                    [
                        ft.Icon(icon, color=color, size=28),
                        txt(label, 11, DARK_TXT, True, text_align=ft.TextAlign.CENTER),
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=4,
                ),
            )

        return ft.Column(
            [
                top,
                balance_card,
                ft.Row(
                    [
                        txt("Résumé du mois", 18, WHITE, True),
                        ft.TextButton(
                            content=txt("Voir plus  ›", 13, GREEN_L),
                            on_click=lambda e: self.go("reports"),
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Row(
                    [
                        summary(
                            "Revenus",
                            mon["revenu"],
                            ft.Icons.ARROW_UPWARD,
                            GREEN,
                            GREEN_D,
                        ),
                        summary(
                            "Dépenses",
                            mon["depense"],
                            ft.Icons.ARROW_DOWNWARD,
                            RED,
                            "#B91C1C",
                        ),
                    ],
                    spacing=10,
                ),
                saving,
                txt("Actions rapides", 18, WHITE, True),
                ft.Row(
                    [
                        tile(
                            "Ajouter une dépense",
                            ft.Icons.ACCOUNT_BALANCE_WALLET,
                            RED,
                            lambda e: self.dlg_tx("depense"),
                        ),
                        tile(
                            "Ajouter un revenu",
                            ft.Icons.ADD_CIRCLE,
                            GREEN,
                            lambda e: self.dlg_tx("revenu"),
                        ),
                        tile(
                            "Gérer mes dettes",
                            ft.Icons.HANDSHAKE,
                            BLUE,
                            lambda e: self.go("debts"),
                        ),
                        tile(
                            "Fixer un objectif",
                            ft.Icons.TRACK_CHANGES,
                            PURPLE,
                            lambda e: self.dlg_goal(),
                        ),
                    ],
                    spacing=8,
                ),
            ],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    # ---------- transactions ----------
    def tx_item(self, r):
        pos = r["type"] == "revenu"
        icon, color = (CAT_REV if pos else CAT_DEP).get(
            r["category"], (ft.Icons.MORE_HORIZ, MUTED)
        )
        return ft.Container(
            bgcolor=CARD,
            border_radius=16,
            padding=12,
            on_click=lambda e, r=r: self.confirm(
                "Supprimer ?",
                f"Supprimer « {r['title']} » ({money(r['amount'])}) ?",
                lambda: (self.db.del_tx(r["id"]), self.render()),
            ),
            content=ft.Row(
                [
                    circle(icon, color, 44),
                    ft.Column(
                        [
                            txt(
                                r["title"],
                                15,
                                WHITE,
                                True,
                                max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            txt(show_date(r["date"]), 12, MUTED),
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    txt(
                        ("+" if pos else "-") + money(r["amount"]),
                        14,
                        GREEN_L if pos else RED,
                        True,
                    ),
                ],
                spacing=12,
            ),
        )

    def v_tx(self):
        kind = {"Toutes": None, "Revenus": "revenu", "Dépenses": "depense"}[self.filter]
        rows = self.db.transactions(self.uid, kind, self.search)

        def pick(o):
            self.filter = o
            self.render()

        items = [self.tx_item(r) for r in rows] or [
            ft.Container(
                content=txt("Aucune transaction.", 14, MUTED),
                padding=30,
                alignment=ft.Alignment.CENTER,
            )
        ]
        return ft.Column(
            [
                self.header(
                    "Transactions",
                    "home",
                    ft.IconButton(
                        icon=ft.Icons.FILTER_LIST,
                        icon_color=GREEN_L if self.search else WHITE,
                        on_click=lambda e: self.dlg_search(),
                    ),
                ),
                self.tabs(["Toutes", "Revenus", "Dépenses"], self.filter, pick),
                ft.Column(items, spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                pill(
                    "Ajouter une transaction",
                    lambda e: self.dlg_tx("depense"),
                    ft.Icons.ADD,
                    height=48,
                ),
            ],
            spacing=12,
            expand=True,
        )

    def dlg_search(self):
        field = ft.TextField(
            label="Rechercher (libellé ou catégorie)",
            value=self.search,
            **TF,
            width=float("inf"),
        )

        def apply(e):
            self.search = field.value.strip()
            self.close_form()
            self.render()

        def clear(e):
            self.search = ""
            self.close_form()
            self.render()

        self.dialog(
            "Filtrer",
            [
                field,
                ft.TextButton(
                    content=txt("Effacer le filtre", 13, MUTED), on_click=clear
                ),
            ],
            apply,
            "Appliquer",
        )

    def dlg_tx(self, kind="depense"):
        st = {
            "kind": kind,
            "cat": next(iter(CAT_DEP if kind == "depense" else CAT_REV)),
        }
        title = ft.TextField(label="Libellé (ex : Courses)", **TF, width=float("inf"))
        amount = ft.TextField(
            label="Montant (FCFA)",
            keyboard_type=ft.KeyboardType.NUMBER,
            input_filter=ft.NumbersOnlyInputFilter(),
            **TF,
            width=float("inf"),
        )
        dt = ft.TextField(
            label="Date (JJ/MM/AAAA)",
            value=date.today().strftime("%d/%m/%Y"),
            **TF,
            width=float("inf"),
        )
        cat_box = ft.Container()

        def cats():
            return CAT_DEP if st["kind"] == "depense" else CAT_REV

        def build_cats():
            cat_box.content = chip_row(
                list(cats()), st["cat"], lambda v: st.update(cat=v)
            )

        def set_kind(v):
            st["kind"] = "revenu" if v == "Revenu" else "depense"
            st["cat"] = next(iter(cats()))
            build_cats()
            cat_box.update()

        build_cats()

        def save(e):
            a, iso = parse_amount(amount.value), parse_date(dt.value)
            if not a:
                return self.toast("Montant invalide", True)
            if not iso:
                return self.toast("Date invalide (JJ/MM/AAAA)", True)
            self.db.add_tx(
                self.uid,
                st["kind"],
                title.value.strip() or st["cat"],
                st["cat"],
                a,
                iso,
            )
            self.done("Transaction ajoutée")

        self.dialog(
            "Nouvelle transaction",
            [
                chip_row(
                    ["Dépense", "Revenu"],
                    "Revenu" if kind == "revenu" else "Dépense",
                    set_kind,
                ),
                title,
                amount,
                txt("Catégorie", 13, MUTED),
                cat_box,
                dt,
            ],
            save,
        )

    # ---------- rapports ----------
    def v_reports(self):
        d, uid = self.db, self.uid
        start = month_start(PERIODS[self.period])
        tot = d.totals(uid, start)
        rev = top_with_other(d.by_category(uid, "revenu", start))
        dep = top_with_other(d.by_category(uid, "depense", start))
        rev_total, dep_total = tot["revenu"], tot["depense"]

        def pick(o):
            self.period = o
            self.render()

        def col(cat, kind):
            table = CAT_REV if kind == "revenu" else CAT_DEP
            return table.get(cat, (ft.Icons.MORE_HORIZ, MUTED))

        sections = [
            fch.PieChartSection(value=v, color=col(c, "revenu")[1], radius=22)
            for c, v in rev
        ] or [fch.PieChartSection(value=1, color="#2A3652", radius=22)]

        donut = ft.Stack(
            width=190,
            height=190,
            controls=[
                fch.PieChart(
                    sections=sections,
                    sections_space=2,
                    center_space_radius=62,
                    width=190,
                    height=190,
                ),
                ft.Container(
                    width=190,
                    height=190,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Column(
                        [
                            txt(
                                f"{rev_total:,}".replace(",", "\u202f"), 22, WHITE, True
                            ),
                            txt("FCFA", 12, WHITE, True),
                            txt("Revenus", 12, MUTED),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=0,
                    ),
                ),
            ],
        )

        legend = [
            ft.Row(
                [
                    ft.Container(
                        width=12,
                        height=12,
                        border_radius=6,
                        bgcolor=col(c, "revenu")[1],
                    ),
                    ft.Container(content=txt(c, 14), expand=True),
                    txt(f"{round(v * 100 / rev_total)}%", 14, WHITE, True),
                ],
                spacing=10,
            )
            for c, v in rev
        ]

        dep_rows = []
        for c, v in dep:
            icon, color = col(c, "depense")
            p = v / dep_total if dep_total else 0
            dep_rows.append(
                ft.Row(
                    [
                        circle(icon, "#1E293B", 38, color),
                        ft.Column(
                            [
                                ft.Row(
                                    [
                                        txt(c, 14, WHITE, True),
                                        txt(f"{round(p * 100)}%", 13, WHITE, True),
                                    ],
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                ),
                                bar(p, color),
                            ],
                            spacing=4,
                            expand=True,
                        ),
                    ],
                    spacing=10,
                )
            )

        empty = txt("Aucune donnée sur cette période.", 14, MUTED)
        return ft.Column(
            [
                ft.Row(
                    [
                        ft.Container(width=48),
                        ft.Container(
                            content=txt("Rapports", 20, WHITE, True),
                            expand=True,
                            alignment=ft.Alignment.CENTER,
                        ),
                        ft.Icon(ft.Icons.CALENDAR_MONTH, color=WHITE, size=26),
                    ],
                ),
                self.tabs(list(PERIODS), self.period, pick),
                ft.Row([donut], alignment=ft.MainAxisAlignment.CENTER),
                ft.Column(legend or [empty], spacing=8),
                ft.Row(
                    [
                        card(
                            ft.Column(
                                [
                                    txt("Dépenses", 12, MUTED),
                                    txt(money(dep_total), 14, RED, True),
                                ],
                                spacing=2,
                            ),
                            CARD2,
                            expand=True,
                        ),
                        card(
                            ft.Column(
                                [
                                    txt("Épargné (reste)", 12, MUTED),
                                    txt(
                                        money(rev_total - dep_total), 14, GREEN_L, True
                                    ),
                                ],
                                spacing=2,
                            ),
                            CARD2,
                            expand=True,
                        ),
                    ],
                    spacing=10,
                ),
                card(
                    ft.Column(
                        [
                            txt("Dépenses par catégorie", 16, WHITE, True),
                            *(dep_rows or [empty]),
                        ],
                        spacing=12,
                    ),
                    CARD,
                ),
            ],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    # ---------- dettes ----------
    def v_debts(self):
        rows = self.db.debts(self.uid)
        owe = sum(r["total"] - r["paid"] for r in rows if r["kind"] == "je_dois")
        due = sum(r["total"] - r["paid"] for r in rows if r["kind"] == "on_me_doit")

        def item(r):
            mine = r["kind"] == "je_dois"
            rest = r["total"] - r["paid"]
            finished = rest <= 0
            sub = "Je dois" if mine else "On me doit"
            if r["due_date"]:
                sub += f"  •  échéance {show_date(r['due_date'])}"
            return card(
                ft.Column(
                    [
                        ft.Row(
                            [
                                circle(
                                    ft.Icons.HANDSHAKE, RED if mine else GREEN_D, 40
                                ),
                                ft.Column(
                                    [
                                        txt(r["person"], 15, WHITE, True),
                                        txt(sub, 12, MUTED),
                                    ],
                                    spacing=2,
                                    expand=True,
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.DELETE_OUTLINE,
                                    icon_color=MUTED,
                                    on_click=lambda e, r=r: self.confirm(
                                        "Supprimer ?",
                                        f"Supprimer la dette de {r['person']} ?",
                                        lambda: (
                                            self.db.del_debt(r["id"]),
                                            self.render(),
                                        ),
                                    ),
                                ),
                            ],
                            spacing=10,
                        ),
                        bar(
                            r["paid"] / r["total"],
                            GREEN if finished else (RED if mine else BLUE),
                        ),
                        ft.Row(
                            [
                                txt(
                                    "Soldée ✅" if finished else f"Reste {money(rest)}",
                                    13,
                                    GREEN_L if finished else WHITE,
                                    True,
                                ),
                                txt(f"sur {money(r['total'])}", 12, MUTED),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        *(
                            []
                            if finished
                            else [
                                pill(
                                    "Rembourser" if mine else "Encaisser",
                                    lambda e, r=r: self.dlg_pay(r),
                                    outlined=True,
                                    height=40,
                                )
                            ]
                        ),
                    ],
                    spacing=8,
                )
            )

        return ft.Column(
            [
                self.header("Gestion des dettes"),
                ft.Row(
                    [
                        card(
                            ft.Column(
                                [
                                    txt("Je dois", 12, MUTED),
                                    txt(money(owe), 15, RED, True),
                                ],
                                spacing=2,
                            ),
                            CARD2,
                            expand=True,
                        ),
                        card(
                            ft.Column(
                                [
                                    txt("On me doit", 12, MUTED),
                                    txt(money(due), 15, GREEN_L, True),
                                ],
                                spacing=2,
                            ),
                            CARD2,
                            expand=True,
                        ),
                    ],
                    spacing=10,
                ),
                ft.Column(
                    [item(r) for r in rows]
                    or [
                        ft.Container(
                            content=txt("Aucune dette enregistrée.", 14, MUTED),
                            padding=30,
                            alignment=ft.Alignment.CENTER,
                        )
                    ],
                    spacing=10,
                    scroll=ft.ScrollMode.AUTO,
                    expand=True,
                ),
                pill(
                    "Ajouter une dette",
                    lambda e: self.dlg_debt(),
                    ft.Icons.ADD,
                    height=48,
                ),
            ],
            spacing=12,
            expand=True,
        )

    def dlg_debt(self):
        st = {"kind": "je_dois"}
        person = ft.TextField(label="Personne / organisme", **TF, width=float("inf"))
        amount = ft.TextField(
            label="Montant total (FCFA)",
            keyboard_type=ft.KeyboardType.NUMBER,
            input_filter=ft.NumbersOnlyInputFilter(),
            **TF,
            width=float("inf"),
        )
        due = ft.TextField(
            label="Échéance (JJ/MM/AAAA) — facultatif", **TF, width=float("inf")
        )

        def save(e):
            a = parse_amount(amount.value)
            if not person.value.strip() or not a:
                return self.toast("Nom et montant requis", True)
            iso = None
            if due.value.strip():
                iso = parse_date(due.value)
                if not iso:
                    return self.toast("Date invalide (JJ/MM/AAAA)", True)
            self.db.add_debt(self.uid, person.value.strip(), st["kind"], a, iso)
            self.done("Dette ajoutée")

        self.dialog(
            "Nouvelle dette",
            [
                chip_row(
                    ["Je dois", "On me doit"],
                    "Je dois",
                    lambda v: st.update(
                        kind="je_dois" if v == "Je dois" else "on_me_doit"
                    ),
                ),
                person,
                amount,
                due,
            ],
            save,
        )

    def dlg_pay(self, r):
        rest = r["total"] - r["paid"]
        amount = ft.TextField(
            label=f"Montant (reste {money(rest)})",
            keyboard_type=ft.KeyboardType.NUMBER,
            input_filter=ft.NumbersOnlyInputFilter(),
            **TF,
            width=float("inf"),
        )

        def save(e):
            a = parse_amount(amount.value)
            if not a:
                return self.toast("Montant invalide", True)
            self.db.pay_debt(r["id"], a)
            self.done("Paiement enregistré")

        self.dialog(f"{r['person']}", [amount], save)

    # ---------- objectifs ----------
    def v_goals(self):
        goals = self.db.goals(self.uid)

        def item(g):
            p = g["saved"] / g["target"]
            sub = f"Objectif : {money(g['target'])}"
            if g["deadline"]:
                sub += f"  •  avant le {show_date(g['deadline'])}"
            reached = g["saved"] >= g["target"]
            return card(
                ft.Column(
                    [
                        ft.Row(
                            [
                                circle(ft.Icons.TRACK_CHANGES, RED, 40),
                                ft.Column(
                                    [
                                        txt(g["name"], 15, WHITE, True),
                                        txt(sub, 12, MUTED),
                                    ],
                                    spacing=2,
                                    expand=True,
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.DELETE_OUTLINE,
                                    icon_color=MUTED,
                                    on_click=lambda e, g=g: self.confirm(
                                        "Supprimer ?",
                                        f"Supprimer l'objectif « {g['name']} » ?",
                                        lambda: (
                                            self.db.del_goal(g["id"]),
                                            self.render(),
                                        ),
                                    ),
                                ),
                            ],
                            spacing=10,
                        ),
                        bar(p, GREEN),
                        ft.Row(
                            [
                                txt(money(g["saved"]), 14, GREEN_L, True),
                                txt(f"{int(p * 100)}%", 13, WHITE, True),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        *(
                            []
                            if reached
                            else [
                                pill(
                                    "Ajouter de l'argent",
                                    lambda e, g=g: self.dlg_contrib(g),
                                    outlined=True,
                                    height=40,
                                )
                            ]
                        ),
                    ],
                    spacing=8,
                )
            )

        return ft.Column(
            [
                self.header("Objectifs d'épargne"),
                ft.Column(
                    [item(g) for g in goals]
                    or [
                        ft.Container(
                            content=txt("Aucun objectif pour l'instant.", 14, MUTED),
                            padding=30,
                            alignment=ft.Alignment.CENTER,
                        )
                    ],
                    spacing=10,
                    scroll=ft.ScrollMode.AUTO,
                    expand=True,
                ),
                pill(
                    "Fixer un objectif",
                    lambda e: self.dlg_goal(),
                    ft.Icons.ADD,
                    height=48,
                ),
            ],
            spacing=12,
            expand=True,
        )

    def dlg_goal(self):
        name = ft.TextField(label="Objectif (voyage, études, commerce…)", **TF)
        target = ft.TextField(
            label="Montant à atteindre (FCFA)",
            keyboard_type=ft.KeyboardType.NUMBER,
            input_filter=ft.NumbersOnlyInputFilter(),
            **TF,
        )
        dl = ft.TextField(
            label="Date limite (JJ/MM/AAAA) — facultatif", **TF, width=300
        )

        def save(e):
            a = parse_amount(target.value)
            if not name.value.strip() or not a:
                return self.toast("Nom et montant requis", True)
            iso = None
            if dl.value.strip():
                iso = parse_date(dl.value)
                if not iso:
                    return self.toast("Date invalide (JJ/MM/AAAA)", True)
            self.db.add_goal(self.uid, name.value.strip(), a, iso)
            self.done("Objectif créé")

        self.dialog("Nouvel objectif", [name, target, dl], save)

    def dlg_contrib(self, g):
        amount = ft.TextField(
            label="Montant à ajouter (FCFA)",
            keyboard_type=ft.KeyboardType.NUMBER,
            input_filter=ft.NumbersOnlyInputFilter(),
            **TF,
            width=float("inf"),
        )

        def save(e):
            a = parse_amount(amount.value)
            if not a:
                return self.toast("Montant invalide", True)
            self.db.contribute(g["id"], a)
            self.done("Épargne ajoutée")

        self.dialog(g["name"], [amount], save)

    # ---------- profil ----------
    def v_profile(self):
        saved, target = self.db.goals_totals(self.uid)
        sp = int(saved * 100 / target) if target else 0

        def feature(icon, color, title, sub, button, fn, extra=None):
            return card(
                ft.Column(
                    [
                        ft.Row(
                            [
                                circle(icon, color, 46),
                                ft.Column(
                                    [txt(title, 15, WHITE, True), txt(sub, 12, MUTED)],
                                    spacing=2,
                                    expand=True,
                                ),
                            ],
                            spacing=12,
                        ),
                        *([extra] if extra else []),
                        pill(button, fn, ft.Icons.ARROW_FORWARD, height=42),
                    ],
                    spacing=10,
                )
            )

        checks = [
            "Simple à utiliser",
            "100% hors ligne",
            "Adaptée au contexte local",
            "Sécurisée et fiable",
        ]
        return ft.Column(
            [
                ft.Row(
                    [
                        circle(ft.Icons.PERSON, "#475569", 64),
                        ft.Column(
                            [
                                txt(self.name, 20, WHITE, True),
                                txt("Compte local", 13, MUTED),
                            ],
                            spacing=0,
                        ),
                    ],
                    spacing=14,
                ),
                feature(
                    ft.Icons.HANDSHAKE,
                    BLUE,
                    "Gestion des dettes",
                    "Suivez vos dettes et planifiez leur remboursement.",
                    "Voir mes dettes",
                    lambda e: self.go("debts"),
                ),
                feature(
                    ft.Icons.TRACK_CHANGES,
                    RED,
                    "Objectifs d'épargne",
                    "Épargnez pour vos projets (voyage, études, commerce…).",
                    "Voir mes objectifs",
                    lambda e: self.go("goals"),
                    ft.Row(
                        [
                            ft.Container(content=bar(sp / 100), expand=True),
                            txt(f"{sp}%", 13, WHITE, True),
                        ],
                        spacing=8,
                    ),
                ),
                feature(
                    ft.Icons.SETTINGS,
                    MUTED,
                    "Paramètres",
                    "Personnalisez votre expérience : notifications, données…",
                    "Accéder aux paramètres",
                    lambda e: self.go("settings"),
                ),
                ft.Container(
                    border=ft.Border.all(2, GREEN),
                    border_radius=16,
                    padding=14,
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Icon(ft.Icons.CHECK, color=GREEN_L, size=20),
                                    txt(c, 14),
                                ],
                                spacing=10,
                            )
                            for c in checks
                        ],
                        spacing=8,
                    ),
                ),
            ],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    # ---------- paramètres ----------
    def v_settings(self):
        d, uid = self.db, self.uid

        def switch_row(label, key, default):
            return ft.Row(
                [
                    ft.Container(content=txt(label, 14), expand=True),
                    ft.Switch(
                        value=d.get_setting(uid, key, default) == "1",
                        active_color=GREEN,
                        on_change=lambda e, k=key: d.set_setting(
                            uid, k, "1" if e.control.value else "0"
                        ),
                    ),
                ],
            )

        def logout():
            self.uid, self.name = None, ""
            self.go("welcome")

        return ft.Column(
            [
                self.header("Paramètres"),
                card(
                    ft.Column(
                        [
                            switch_row(
                                "Notifications (échéances, objectifs)", "notifs", "1"
                            ),
                            switch_row("Masquer le solde par défaut", "hide", "0"),
                            ft.Row(
                                [
                                    ft.Container(
                                        content=txt("Devise", 14), expand=True
                                    ),
                                    txt("FCFA", 14, GREEN_L, True),
                                ]
                            ),
                            ft.Row(
                                [
                                    ft.Container(
                                        content=txt("Langue", 14), expand=True
                                    ),
                                    txt("Français", 14, GREEN_L, True),
                                ]
                            ),
                            ft.Row(
                                [
                                    ft.Container(content=txt("Thème", 14), expand=True),
                                    txt("Sombre", 14, GREEN_L, True),
                                ]
                            ),
                        ],
                        spacing=10,
                    )
                ),
                pill(
                    "Réinitialiser mes données",
                    lambda e: self.confirm(
                        "Réinitialiser ?",
                        "Toutes vos transactions, dettes et objectifs seront supprimés.",
                        lambda: (d.reset(uid), self.go("home")),
                    ),
                    ft.Icons.DELETE_OUTLINE,
                    outlined=True,
                ),
                pill("Se déconnecter", lambda e: logout(), ft.Icons.LOGOUT),
                txt(
                    "GestionFinance+ v1.0.0 — données stockées localement (SQLite).",
                    12,
                    MUTED,
                    text_align=ft.TextAlign.CENTER,
                ),
            ],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )


def main(page: ft.Page):
    App(page)


ft.run(main)
