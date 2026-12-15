import shutil
from tkinter import messagebox


def enough_disk_space(path, required_space, root=None):
    try:
        return shutil.disk_usage(path).free >= required_space * 1.1
    except Exception:
        if root is not None:
            root.after(0, lambda: messagebox.showerror("Ошибка", "Не удалось проверить количество свободного места"))
        return True
