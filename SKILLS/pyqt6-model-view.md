---
id: pyqt6-model-view
title: PyQt6 model-view (QAbstractTableModel) (single file)
keywords: model, view, QAbstractTableModel, QTableView, QAbstractListModel, QListView, QSortFilterProxyModel, modello, vista, tabella, lista
---
# Recipe: PyQt6 model-view (single file)

STEPS:
1. Create project/main.py from the TEMPLATE; replace ONLY {{...}}.
2. done=true.

TEMPLATE (keep every line that has no {{...}} exactly as-is):
```python
import sys
from PyQt6.QtCore import QAbstractTableModel, Qt
from PyQt6.QtWidgets import QApplication, QTableView


class {{ MODEL }}(QAbstractTableModel):
    def __init__(self, data=None):
        super().__init__()
        self._data = data or []

    def rowCount(self, parent=None):
        return len(self._data)

    def columnCount(self, parent=None):
        return len(self._data[0]) if self._data else 0

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if index.isValid() and role == Qt.ItemDataRole.DisplayRole:
            return self._data[index.row()][index.column()]
        return None

    def headerData(self, section, orientation,
                   role=Qt.ItemDataRole.DisplayRole):
        return f"Col {section}" if role == Qt.ItemDataRole.DisplayRole else None


def main():
    app = QApplication(sys.argv)
    model = {{ MODEL }}([["a", "b"], ["c", "d"]])
    view = QTableView()
    view.setModel(model)
    view.show()
    print("ROWS=2")
    print("COLS=2")
    sys.exit(0)


if __name__ == "__main__":
    main()
```

RULES:
- ONE file project/main.py; stdlib + PyQt6 only (NEVER PyQt5/PySide2).
- QAbstractTableModel requires rowCount, columnCount, data, headerData.
- Call view.show() before sys.exit(0); keep the requested markers exact.
