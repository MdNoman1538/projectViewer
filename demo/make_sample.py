"""Build the made-up sample project shown in the hosted demo: a small bookshop.

    python demo/make_sample.py /tmp/bookshop      # then: projectviewer export /tmp/bookshop -o demo/site

Everything here is invented (this repository is public). The history is written to show each
viewer feature: modules and calls, an API, database tables, tests reaching code over HTTP,
commits with `Changes:` notes, a moved file, and one uncommitted change (the "Live" view).
Dates and the author are fixed, so the snapshot only changes when this script does.
"""

import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

ENV = {
    "GIT_AUTHOR_NAME": "Demo Developer",
    "GIT_AUTHOR_EMAIL": "demo@example.com",
    "GIT_COMMITTER_NAME": "Demo Developer",
    "GIT_COMMITTER_EMAIL": "demo@example.com",
}


def git(root: Path, *args: str, when: str | None = None) -> None:
    env = {**os.environ, **ENV}
    if when:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = when
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, env=env)


def write(root: Path, files: dict[str, str]) -> None:
    for rel, code in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(code).lstrip("\n"), encoding="utf-8")


def commit(root: Path, message: str, when: str) -> None:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", textwrap.dedent(message).strip(), when=when)


def main(target: str) -> int:
    root = Path(target)
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")

    write(
        root,
        {
            "bookshop/__init__.py": "",
            "bookshop/catalog/__init__.py": "",
            "bookshop/catalog/books.py": """
            from bookshop.db import query


            def find_book(isbn):
                return query("SELECT isbn, title, price FROM books WHERE isbn = ?", isbn)


            def search(text):
                return query("SELECT isbn, title FROM books WHERE title LIKE ?", f"%{text}%")
            """,
            "bookshop/db.py": """
            import sqlite3

            DB = "bookshop.sqlite"


            def query(sql, *args):
                with sqlite3.connect(DB) as con:
                    return con.execute(sql, args).fetchall()


            def execute(sql, *args):
                with sqlite3.connect(DB) as con:
                    con.execute(sql, args)
            """,
            "bookshop/orders/__init__.py": "",
            "bookshop/orders/cart.py": """
            from bookshop.catalog.books import find_book
            from bookshop.pricing import line_price


            class Cart:
                def __init__(self):
                    self.lines = []

                def add(self, isbn, quantity=1):
                    book = find_book(isbn)
                    self.lines.append((book, quantity))

                def total(self):
                    return sum(line_price(book, qty) for book, qty in self.lines)
            """,
            "bookshop/pricing.py": """
            def line_price(book, quantity):
                return book[2] * quantity
            """,
            "bookshop/api.py": """
            from fastapi import FastAPI

            from bookshop.catalog.books import search
            from bookshop.orders.cart import Cart

            app = FastAPI()


            @app.get("/books")
            def list_books(q: str = ""):
                return search(q)


            @app.post("/cart/total")
            def cart_total(isbns: list[str]):
                cart = Cart()
                for isbn in isbns:
                    cart.add(isbn)
                return {"total": cart.total()}
            """,
            "tests/test_api.py": """
            from fastapi.testclient import TestClient

            from bookshop.api import app

            client = TestClient(app)


            def test_books_are_listed():
                assert client.get("/books").status_code == 200
            """,
        },
    )
    commit(
        root,
        """
        feat: catalog, cart and a small API

        Changes:
        - bookshop/catalog/books.py::find_book: look a book up by ISBN
        - bookshop/orders/cart.py::Cart.total: sum of the line prices
        - bookshop/api.py::cart_total: total of a list of ISBNs
        """,
        "2026-11-02T10:00:00+02:00",
    )

    write(
        root,
        {
            "bookshop/pricing.py": """
            VAT = 0.10  # books


            def line_price(book, quantity):
                return round(book[2] * quantity * (1 + VAT), 2)
            """,
            "tests/test_pricing.py": """
            from bookshop.pricing import line_price


            def test_vat_is_added():
                assert line_price(("1", "A book", 10.0), 2) == 22.0
            """,
        },
    )
    commit(
        root,
        """
        fix(pricing): prices include VAT

        Changes:
        - bookshop/pricing.py::line_price: add 10 % VAT for books, rounded to cents
        - tests/test_pricing.py::test_vat_is_added: VAT on two copies
        """,
        "2026-11-05T14:30:00+02:00",
    )

    (root / "bookshop/orders").mkdir(exist_ok=True)
    git(root, "mv", "bookshop/pricing.py", "bookshop/orders/pricing.py")
    for rel in ["bookshop/orders/cart.py", "tests/test_pricing.py"]:
        p = root / rel
        p.write_text(p.read_text().replace("bookshop.pricing", "bookshop.orders.pricing"))
    commit(
        root,
        """
        refactor: pricing belongs to orders

        Changes:
        - bookshop/orders/pricing.py: moved from bookshop/pricing.py, no behaviour change
        """,
        "2026-11-09T09:15:00+02:00",
    )

    write(
        root,
        {
            "bookshop/orders/checkout.py": """
            from bookshop.db import execute
            from bookshop.orders.cart import Cart


            def place_order(cart: Cart, customer):
                execute("INSERT INTO orders (customer, total) VALUES (?, ?)", customer, cart.total())
            """,
        },
    )
    commit(
        root,
        """
        feat(orders): place an order

        Changes:
        - bookshop/orders/checkout.py::place_order: store the order and its total
        """,
        "2026-11-12T16:45:00+02:00",
    )

    # Uncommitted work: what an agent is changing right now (the viewer's "Live" view).
    p = root / "bookshop/catalog/books.py"
    p.write_text(
        p.read_text().replace("SELECT isbn, title FROM books", "SELECT isbn, title, price FROM books")
    )
    print(f"sample project ready: {root}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "bookshop"))
