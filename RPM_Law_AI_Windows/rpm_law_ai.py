# -*- coding: utf-8 -*-
"""
RPM Law Assistant — desktop prototype for Windows.
Uses the uploaded RPM law collection as its only legal source.
AI mode requires an OpenAI API key. Without a key, local law search remains available.
"""
import json, os, re, sys, threading, urllib.request, urllib.error, tkinter as tk
from tkinter import ttk, messagebox

APP_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
# В one-file EXE законы читаются из встроенных ресурсов PyInstaller.
RESOURCE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
DATA_FILE = os.path.join(RESOURCE_DIR, "laws.json")
# Настройки хранятся отдельно от EXE, чтобы программа могла работать из любой папки.
CONFIG_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "RPM Law AI")
os.makedirs(CONFIG_DIR, exist_ok=True)
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

LAWS = load_json(DATA_FILE, [])
CONFIG = load_json(CONFIG_FILE, {
    "api_key": "",
    "model": "gpt-4.1-mini",
    "base_url": "https://api.openai.com/v1/chat/completions"
})

STOP = set("""и в во на не что это как а по к от для с со или ли же если при из за до над под об без его её их она он они гражданин гражданина гражданину граждане лицо лица лицом человек территории штата""".split())

def tokens(s):
    return [x for x in re.findall(r"[а-яёa-z0-9.]+", s.lower()) if len(x) > 1 and x not in STOP]

def search_laws(query, limit=8):
    q = tokens(query)
    if not q:
        return []
    qset = set(q)
    scored = []
    for item in LAWS:
        text = item.get("text", "")
        low = text.lower()
        words = set(tokens(text))
        overlap = qset & words
        if not overlap:
            continue
        # Rare/long terms matter more; exact legal article references get a strong boost.
        score = sum((1.0 + min(len(w), 12) / 12) for w in overlap)
        score += sum(1.7 for w in q if len(w) >= 6 and w in low)
        for ref in re.findall(r"\b\d{1,2}\.\d+(?:\.\d+)?\b", query):
            if ref in text:
                score += 12
        if len(overlap) >= 2:
            score += len(overlap) * 0.6
        if score > 0:
            scored.append((score, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    # Avoid returning many adjacent duplicate chunks.
    result, seen = [], set()
    for score, item in scored:
        normalized = re.sub(r"\W+", "", item["text"].lower())[:180]
        if normalized in seen:
            continue
        seen.add(normalized)
        result.append(item)
        if len(result) >= limit:
            break
    return result

def ask_openai(question, sources):
    key = CONFIG.get("api_key", "").strip()
    if not key:
        return None, "API-ключ не настроен. Доступен локальный поиск по законам."
    base = CONFIG.get("base_url", "").strip().rstrip("/")
    model = CONFIG.get("model", "gpt-4.1-mini").strip()
    source_text = "\n\n".join(
        f"[Источник {i+1}; раздел: {s.get('section','')}] {s['text']}"
        for i, s in enumerate(sources)
    )
    system = (
        "Ты — юридический помощник RolePlay-сервера RPM. Отвечай ТОЛЬКО на основании "
        "переданных выдержек из загруженного законодательства RPM. Не используй право "
        "реальных стран и не выдумывай статьи, наказания, полномочия или процедуры. "
        "Если выдержек недостаточно, прямо скажи, чего не хватает. Разделяй: "
        "1) подтверждённые нормы; 2) возможную квалификацию; 3) факты, которые надо "
        "уточнить. Не утверждай виновность окончательно — укажи, что квалификация зависит "
        "от доказательств и обстоятельств. Для каждого вывода приводи точный номер статьи, "
        "пункт/главу и наказание, только если они есть в источниках. Если нормы могут "
        "применяться альтернативно, объясни условия. Пиши по-русски, структурированно и кратко."
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": f"Вопрос/ситуация:\n{question}\n\nВыдержки из законодательства RPM:\n{source_text}"}
        ],
        "temperature": 0.1
    }
    req = urllib.request.Request(
        base,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            data = json.loads(response.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"], None
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8", errors="replace")[:1200]
        except Exception:
            detail = str(e)
        return None, f"Ошибка API ({e.code}): {detail}"
    except Exception as e:
        return None, f"Не удалось получить ответ от ИИ: {e}"

class App:
    BG = "#10151d"
    PANEL = "#18212d"
    PANEL2 = "#202c3a"
    FG = "#e8eef5"
    MUTED = "#9eacbd"
    ACCENT = "#67a7ff"

    def __init__(self, root):
        self.root = root
        root.title("RPM — Юридический ИИ-помощник")
        root.geometry("1120x760")
        root.minsize(850, 600)
        root.configure(bg=self.BG)
        self.setup_style()
        self.build()
        self.add_message("assistant",
            "Привет! Я юридический помощник RPM.\n\n"
            "Опиши ситуацию обычными словами — например: «Гражданин проник на парковку PD». "
            "Я найду подходящие нормы в загруженных законах и, если настроен API-ключ, "
            "сформирую юридический разбор с указанием статей.")
        self.status_var.set(f"Загружено фрагментов законодательства: {len(LAWS)}")

    def setup_style(self):
        style = ttk.Style()
        try: style.theme_use("clam")
        except Exception: pass
        style.configure("TButton", font=("Segoe UI", 10), padding=8)
        style.configure("TLabel", background=self.BG, foreground=self.FG, font=("Segoe UI", 10))
        style.configure("TEntry", fieldbackground=self.PANEL2, foreground=self.FG)

    def build(self):
        header = tk.Frame(self.root, bg=self.PANEL, height=68)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="RPM", bg=self.PANEL, fg=self.ACCENT,
                 font=("Segoe UI", 20, "bold")).pack(side="left", padx=(22, 10))
        tk.Label(header, text="ЮРИДИЧЕСКИЙ ИИ-ПОМОЩНИК",
                 bg=self.PANEL, fg=self.FG, font=("Segoe UI", 12, "bold")).pack(side="left")
        tk.Button(header, text="⚙ Настройки ИИ", command=self.settings,
                  bg=self.PANEL2, fg=self.FG, relief="flat",
                  activebackground=self.ACCENT, activeforeground="#10151d",
                  font=("Segoe UI", 10), padx=14, pady=8).pack(side="right", padx=18, pady=14)

        body = tk.Frame(self.root, bg=self.BG)
        body.pack(fill="both", expand=True, padx=18, pady=(16, 8))
        left = tk.Frame(body, bg=self.PANEL, width=235)
        left.pack(side="left", fill="y", padx=(0, 14))
        left.pack_propagate(False)
        tk.Label(left, text="ИНСТРУМЕНТЫ", bg=self.PANEL, fg=self.MUTED,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16, pady=(18, 12))
        tk.Button(left, text="＋ Новый вопрос", command=self.new_chat,
                  bg=self.ACCENT, fg="#0b1420", relief="flat",
                  font=("Segoe UI", 10, "bold"), pady=9).pack(fill="x", padx=12)
        tk.Label(left, text="БЫСТРЫЕ ПРИМЕРЫ", bg=self.PANEL, fg=self.MUTED,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16, pady=(24, 10))
        examples = [
            "Гражданин проник на парковку PD",
            "Гражданин не подчинился требованию полиции",
            "Сотрудник превысил полномочия",
            "Человек хранит запрещённое оружие",
            "Какие права есть у задержанного?"
        ]
        for ex in examples:
            tk.Button(left, text=ex, command=lambda q=ex: self.set_question(q),
                      bg=self.PANEL2, fg=self.FG, relief="flat", wraplength=190,
                      justify="left", anchor="w", padx=10, pady=9,
                      activebackground="#30445b").pack(fill="x", padx=10, pady=4)
        tk.Label(left, text="Важно: ИИ не выносит\nсудебных решений. Проверяй\nобстоятельства и доказательства.",
                 bg=self.PANEL, fg=self.MUTED, justify="left",
                 font=("Segoe UI", 9)).pack(side="bottom", anchor="w", padx=15, pady=18)

        main = tk.Frame(body, bg=self.BG)
        main.pack(side="left", fill="both", expand=True)
        self.chat = tk.Text(main, bg=self.BG, fg=self.FG, insertbackground=self.FG,
                            relief="flat", wrap="word", font=("Segoe UI", 11),
                            padx=12, pady=10, spacing1=4, spacing3=8,
                            state="disabled")
        self.chat.pack(fill="both", expand=True)
        self.chat.tag_configure("user", foreground="#8fc1ff", font=("Segoe UI", 10, "bold"))
        self.chat.tag_configure("assistant", foreground="#a7e2bb", font=("Segoe UI", 10, "bold"))
        self.chat.tag_configure("body", foreground=self.FG, font=("Segoe UI", 11))
        self.chat.tag_configure("source", foreground=self.MUTED, font=("Segoe UI", 9))
        self.chat.tag_configure("error", foreground="#ff9b9b", font=("Segoe UI", 10))

        bottom = tk.Frame(main, bg=self.PANEL, padx=10, pady=10)
        bottom.pack(fill="x", pady=(10, 0))
        self.entry = tk.Text(bottom, height=3, bg=self.PANEL2, fg=self.FG,
                             insertbackground=self.FG, relief="flat", wrap="word",
                             font=("Segoe UI", 11), padx=10, pady=8)
        self.entry.pack(side="left", fill="both", expand=True, padx=(0, 10))
        self.entry.bind("<Control-Return>", lambda e: self.send())
        tk.Button(bottom, text="Отправить  ➤", command=self.send,
                  bg=self.ACCENT, fg="#0b1420", relief="flat",
                  font=("Segoe UI", 10, "bold"), padx=18, pady=12).pack(side="right")

        self.status_var = tk.StringVar(value="Готово")
        status = tk.Label(self.root, textvariable=self.status_var, bg=self.BG,
                          fg=self.MUTED, anchor="w", font=("Segoe UI", 9))
        status.pack(fill="x", padx=22, pady=(0, 8))

    def add_message(self, role, content, tag=None):
        self.chat.configure(state="normal")
        label = "ТЫ" if role == "user" else "RPM AI"
        self.chat.insert("end", label + "\n", role)
        self.chat.insert("end", content + "\n\n", tag or "body")
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def set_question(self, q):
        self.entry.delete("1.0", "end")
        self.entry.insert("1.0", q)
        self.entry.focus_set()

    def new_chat(self):
        self.chat.configure(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.configure(state="disabled")
        self.add_message("assistant", "Новый диалог. Опиши ситуацию или задай вопрос по законам RPM.")

    def send(self):
        q = self.entry.get("1.0", "end").strip()
        if not q: return
        self.entry.delete("1.0", "end")
        self.add_message("user", q)
        self.status_var.set("Ищу подходящие нормы законодательства…")
        threading.Thread(target=self.process, args=(q,), daemon=True).start()

    def process(self, q):
        sources = search_laws(q, 9)
        if not sources:
            self.root.after(0, lambda: self.finish(
                "В загруженном законодательстве не удалось найти подходящие положения. "
                "Попробуй описать ситуацию подробнее или укажи предполагаемую статью.", []))
            return
        answer, error = ask_openai(q, sources)
        if answer is None:
            # Search-only fallback: never pretend this is a generated legal conclusion.
            text = ("Не удалось сформировать ответ ИИ.\n" + (error or "") +
                    "\n\nНиже — найденные выдержки из законодательства. "
                    "Это результаты поиска, а не окончательная квалификация.")
            self.root.after(0, lambda: self.finish(text, sources, error=True))
        else:
            self.root.after(0, lambda: self.finish(answer, sources))

    def finish(self, answer, sources, error=False):
        self.add_message("assistant", answer, "error" if error else "body")
        if sources:
            self.chat.configure(state="normal")
            self.chat.insert("end", "НАЙДЕННЫЕ ИСТОЧНИКИ\n", "assistant")
            for s in sources:
                snippet = s["text"].replace("\n", " ")
                if len(snippet) > 550: snippet = snippet[:550] + "…"
                self.chat.insert("end", f"• {s.get('section','Законодательство')}: {snippet}\n", "source")
            self.chat.insert("end", "\n")
            self.chat.configure(state="disabled")
            self.chat.see("end")
        self.status_var.set(f"Найдено выдержек: {len(sources)}")

    def settings(self):
        win = tk.Toplevel(self.root)
        win.title("Настройки ИИ")
        win.configure(bg=self.PANEL)
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()
        pad = {"padx": 16, "pady": 6}
        tk.Label(win, text="Для генерации ответов нужен API-ключ. "
                 "Без ключа работает поиск по законам.",
                 bg=self.PANEL, fg=self.FG, wraplength=430, justify="left").pack(anchor="w", **pad)
        tk.Label(win, text="API key", bg=self.PANEL, fg=self.MUTED).pack(anchor="w", **pad)
        key = tk.Entry(win, width=58, show="•", bg=self.PANEL2, fg=self.FG,
                       insertbackground=self.FG, relief="flat")
        key.pack(**pad)
        key.insert(0, CONFIG.get("api_key", ""))
        tk.Label(win, text="Модель", bg=self.PANEL, fg=self.MUTED).pack(anchor="w", **pad)
        model = tk.Entry(win, width=58, bg=self.PANEL2, fg=self.FG,
                         insertbackground=self.FG, relief="flat")
        model.pack(**pad)
        model.insert(0, CONFIG.get("model", "gpt-4.1-mini"))
        tk.Label(win, text="API endpoint (совместимый с Chat Completions)",
                 bg=self.PANEL, fg=self.MUTED).pack(anchor="w", **pad)
        endpoint = tk.Entry(win, width=58, bg=self.PANEL2, fg=self.FG,
                            insertbackground=self.FG, relief="flat")
        endpoint.pack(**pad)
        endpoint.insert(0, CONFIG.get("base_url", "https://api.openai.com/v1/chat/completions"))

        def save():
            CONFIG["api_key"] = key.get().strip()
            CONFIG["model"] = model.get().strip() or "gpt-4.1-mini"
            CONFIG["base_url"] = endpoint.get().strip()
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(CONFIG, f, ensure_ascii=False, indent=2)
            messagebox.showinfo("RPM AI", "Настройки сохранены.")
            win.destroy()
        tk.Button(win, text="Сохранить", command=save, bg="#67a7ff",
                  fg="#10151d", relief="flat", padx=18, pady=8).pack(pady=16)

if __name__ == "__main__":
    if not LAWS:
        messagebox.showerror("RPM AI", "Не найден laws.json. Помести его рядом с программой.")
    root = tk.Tk()
    App(root)
    root.mainloop()
