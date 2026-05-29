import sqlite3
from datetime import datetime
from typing import Optional


DB_PATH = "reservations.db"
BANQUET_NAME = "Банкет"


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        '''
        CREATE TABLE IF NOT EXISTS reservations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            table_id INTEGER,
            people_count TEXT,
            date TEXT,
            time TEXT,
            name TEXT,
            phone TEXT,
            FOREIGN KEY(user_id) REFERENCES users(user_id),
            FOREIGN KEY(table_id) REFERENCES tables(id)
        )
        '''
    )
    conn.commit()
    conn.close()


def init_user_table():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute(
        '''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            full_name TEXT,
            phone TEXT,
            privacy_policy_accepted INTEGER DEFAULT 0,
            privacy_policy_version TEXT,
            privacy_policy_accepted_at TEXT
        )
        '''
    )

    # Миграция для уже существующей базы:
    # если таблица users уже была создана без новых полей, добавим их через ALTER TABLE
    cursor.execute("PRAGMA table_info(users)")
    existing_columns = {row[1] for row in cursor.fetchall()}

    required_columns = {
        "privacy_policy_accepted": "INTEGER DEFAULT 0",
        "privacy_policy_version": "TEXT",
        "privacy_policy_accepted_at": "TEXT",
    }

    for column_name, column_sql in required_columns.items():
        if column_name not in existing_columns:
            cursor.execute(f"ALTER TABLE users ADD COLUMN {column_name} {column_sql}")

    conn.commit()
    conn.close()

def init_tables_table():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        '''
        CREATE TABLE IF NOT EXISTS tables (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            number INTEGER,
            seats INTEGER,
            status TEXT DEFAULT 'Свободен'
        )
        '''
    )
    conn.commit()
    conn.close()


def get_table_id_by_number(table_number: int) -> Optional[int]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM tables WHERE number = ?", (table_number,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None


def save_reservation(user_id, name, people_count, date, time, phone, table_id=None):
    """Create reservation for a whole day.

    Once a table is reserved for a date, it is considered occupied for the entire day,
    regardless of the chosen time.

    `date` must be ISO YYYY-MM-DD (stored as-is).
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        people_count_int = int(people_count)
    except Exception:
        people_count_int = people_count

    cursor.execute(
        """
        SELECT t.id, t.number, t.seats
        FROM tables t
        LEFT JOIN table_statuses ts
            ON ts.table_id = t.id
           AND ts.status_date = ?
        WHERE COALESCE(ts.status, t.status) != 'Занят'
          AND t.seats >= ?
          AND NOT EXISTS (
              SELECT 1
              FROM reservations r
              WHERE r.table_id = t.id
                AND r.date = ?
          )
        ORDER BY t.seats ASC, t.number ASC
        LIMIT 1
        """,
        (date, people_count_int, date),
    )
    table = cursor.fetchone()

    if not table:
        conn.close()
        print("❌ Нет подходящих столов.")
        return None

    chosen_table_id, _, _ = table

    cursor.execute(
        '''
        INSERT INTO reservations (user_id, name, phone, people_count, date, time, table_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ''',
        (user_id, name, phone, str(people_count), date, time, chosen_table_id),
    )

    reservation_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return reservation_id


def save_reservation_admin(name: str, phone: str, time: str, table_number: int, date: Optional[str] = None):
    """
    Создаёт резерв администратором и возвращает:
    - id новой записи reservations
    - список пользовательских броней, которые были отменены
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    if date is None:
        date = datetime.now().strftime("%Y-%m-%d")

    table_id = get_table_id_by_number(table_number)
    if table_id is None:
        conn.close()
        raise ValueError(f"Table number {table_number} not found")

    affected_reservations = _fetch_affected_user_reservations(cursor, table_id, date)

    # Удаляем все брони на этот стол и дату, затем создаём новый резерв
    cursor.execute(
        """
        DELETE FROM reservations
        WHERE table_id = ? AND date = ?
        """,
        (table_id, date),
    )

    cursor.execute(
        '''
        INSERT INTO reservations (user_id, name, phone, people_count, date, time, table_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ''',
        (None, name, phone, "1", date, time, table_id),
    )
    reservation_id = cursor.lastrowid

    conn.commit()
    conn.close()
    return reservation_id, affected_reservations

def get_all_reservations():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT r.id, u.full_name, u.phone, r.people_count, r.date, r.time
        FROM reservations r
        JOIN users u ON r.user_id = u.user_id
        """
    )
    rows = cursor.fetchall()
    conn.close()

    return [
        {
            "id": row[0],
            "name": row[1],
            "phone": row[2],
            "people_count": row[3],
            "date": row[4],
            "time": row[5],
        }
        for row in rows
    ]


def cancel_reservation(reservation_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM reservations WHERE id = ?", (reservation_id,))
    conn.commit()
    conn.close()


def add_user(
    user_id: int,
    full_name: str,
    phone: str,
    privacy_policy_accepted: int = 0,
    privacy_policy_version: Optional[str] = None,
    privacy_policy_accepted_at: Optional[str] = None,
):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute(
        '''
        INSERT INTO users (
            user_id,
            full_name,
            phone,
            privacy_policy_accepted,
            privacy_policy_version,
            privacy_policy_accepted_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            full_name = excluded.full_name,
            phone = excluded.phone,
            privacy_policy_accepted = excluded.privacy_policy_accepted,
            privacy_policy_version = excluded.privacy_policy_version,
            privacy_policy_accepted_at = excluded.privacy_policy_accepted_at
        ''',
        (
            user_id,
            full_name,
            phone,
            privacy_policy_accepted,
            privacy_policy_version,
            privacy_policy_accepted_at,
        ),
    )

    conn.commit()
    conn.close()

def get_user(user_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT user_id, full_name, phone FROM users WHERE user_id = ?",
        (user_id,)
    )
    user = cursor.fetchone()
    conn.close()
    return user

def get_user_reservations(user_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, date, time, people_count FROM reservations WHERE user_id = ?",
        (user_id,),
    )
    reservations = cursor.fetchall()
    conn.close()
    return reservations


def add_table(number: int, seats: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT id FROM tables WHERE number = ?", (number,))
    result = cursor.fetchone()

    if result:
        cursor.execute("UPDATE tables SET seats = ? WHERE number = ?", (seats, number))
    else:
        cursor.execute(
            "INSERT INTO tables (number, seats, status) VALUES (?, ?, ?)",
            (number, seats, "Свободен"),
        )

    conn.commit()
    conn.close()

def _fetch_affected_user_reservations(cursor, table_id: int, selected_date: Optional[str] = None):
    query = """
        SELECT r.id, r.user_id, t.number, r.date, r.time
        FROM reservations r
        JOIN tables t ON t.id = r.table_id
        WHERE r.table_id = ?
          AND r.user_id IS NOT NULL
    """
    params = [table_id]

    if selected_date is not None:
        query += " AND r.date = ?"
        params.append(selected_date)

    cursor.execute(query, params)
    rows = cursor.fetchall()

    return [
        {
            "reservation_id": row[0],
            "user_id": row[1],
            "table_number": row[2],
            "date": row[3],
            "time": row[4] or "",
        }
        for row in rows
    ]

def remove_table(number: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT id FROM tables WHERE number = ?", (number,))
    result = cursor.fetchone()
    if not result:
        print(f"❌ Стол №{number} не найден.")
        conn.close()
        return []

    table_id = result[0]
    affected_reservations = _fetch_affected_user_reservations(cursor, table_id)

    cursor.execute("DELETE FROM reservations WHERE table_id = ?", (table_id,))
    cursor.execute("DELETE FROM table_statuses WHERE table_id = ?", (table_id,))
    cursor.execute("DELETE FROM tables WHERE id = ?", (table_id,))

    conn.commit()
    conn.close()
    return affected_reservations

def get_all_tables_with_reservations(selected_date: str):
    """Return all tables with reservation info for the selected date.

    `selected_date` is ISO YYYY-MM-DD.
    Any existing reservation row means the table is reserved for that date (time is optional).
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    query = """
        SELECT
            tables.number,
            tables.seats,
            COALESCE(ts.status, tables.status) AS effective_status,
            reservations.id            AS res_id,
            reservations.time          AS res_time,
            reservations.name          AS res_name,
            IFNULL(users.full_name, reservations.name) AS guest_name,
            IFNULL(users.phone, reservations.phone)    AS guest_phone
        FROM tables
        LEFT JOIN table_statuses ts
            ON tables.id = ts.table_id
           AND ts.status_date = ?
        LEFT JOIN reservations
            ON tables.id = reservations.table_id
           AND reservations.date = ?
        LEFT JOIN users
            ON reservations.user_id = users.user_id
        ORDER BY tables.number
    """
    cursor.execute(query, (selected_date, selected_date))
    rows = cursor.fetchall()
    conn.close()

    result = []
    for row in rows:
        number, seats, base_status, res_id, res_time, res_name, full_name, phone = row

        # Normalize legacy 'Резерв' value stored in tables.status
        if base_status == "Резерв":
            base_status = "Свободен"

        if res_id is not None:
            if res_name == BANQUET_NAME:
                status_str = f"🪑 Стол №{number} | {seats}-местный | Банкет"
            else:
                t = res_time.strip() if isinstance(res_time, str) else ""
                t = t if t else "—"
                if full_name and phone:
                    status_str = f"🪑 Стол №{number} | {seats}-местный | Резерв | {t} | {full_name} | {phone}"
                else:
                    status_str = f"🪑 Стол №{number} | {seats}-местный | Резерв | {t}"
        else:
            status_str = f"🪑 Стол №{number} | {seats}-местный | {base_status}"

        result.append({"number": number, "seats": seats, "status": status_str})

    return result


def update_table_status(table_number: int, new_status: str, selected_date: Optional[str] = None):
    """
    Обновляет статус столика и возвращает список пользовательских броней,
    которые были отменены из-за смены статуса.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT id FROM tables WHERE number = ?", (table_number,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        print("Стол не найден.")
        return []

    table_id = row[0]

    if selected_date:
        if new_status == "Резерв":
            conn.close()
            print("Статус 'Резерв' задается через бронирование, а не через update_table_status.")
            return []

        affected_reservations = _fetch_affected_user_reservations(cursor, table_id, selected_date)

        cursor.execute(
            """
            DELETE FROM reservations
            WHERE table_id = ? AND date = ?
            """,
            (table_id, selected_date),
        )
        conn.commit()
        conn.close()

        set_table_status_for_date(table_id, selected_date, new_status)
        return affected_reservations

    cursor.execute("UPDATE tables SET status = ? WHERE number = ?", (new_status, table_number))
    conn.commit()
    conn.close()
    return []

def get_available_seat_options_by_date(date: Optional[str] = None):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    if date:
        cursor.execute(
            """
            SELECT t.seats
            FROM tables t
            LEFT JOIN table_statuses ts
                ON ts.table_id = t.id
               AND ts.status_date = ?
            WHERE COALESCE(ts.status, t.status) != 'Занят'
              AND NOT EXISTS (
                  SELECT 1
                  FROM reservations r
                  WHERE r.table_id = t.id
                    AND r.date = ?
              )
            """,
            (date, date),
        )
    else:
        cursor.execute(
            """
            SELECT seats FROM tables
            WHERE status != 'Занят'
            """
        )

    seats = cursor.fetchall()
    conn.close()
    return sorted(set([row[0] for row in seats]))

def get_available_seat_options():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT seats FROM tables WHERE status != 'Занят'")
    available_seats = [row[0] for row in cursor.fetchall()]
    conn.close()
    return sorted(available_seats)


def clear_old_reservations():
    """Remove reservations for dates strictly before today."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    today = datetime.now().strftime("%Y-%m-%d")
    cursor.execute("DELETE FROM reservations WHERE date < ?", (today,))

    conn.commit()
    conn.close()


# Backward-compatible alias if something imports it
def delete_old_reservations():
    clear_old_reservations()


def is_banquet_active(selected_date: str) -> bool:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT COUNT(1)
        FROM reservations
        WHERE date = ?
          AND user_id IS NULL
          AND name = ?
        """,
        (selected_date, BANQUET_NAME),
    )
    cnt = cursor.fetchone()[0]
    conn.close()
    return cnt > 0


def set_banquet_for_date(selected_date: str):
    """Enable 'Банкет' for date:
    - cancels ALL reservations on this date (including user/admin reservations)
    - returns list of affected user_ids (for notification)
    - marks ALL tables as banquet for this date (time is not used)
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Пользователи, которых нужно уведомить (только реальные user_id)
    cursor.execute(
        """
        SELECT DISTINCT user_id
        FROM reservations
        WHERE date = ?
          AND user_id IS NOT NULL
        """,
        (selected_date,),
    )
    affected_user_ids = [row[0] for row in cursor.fetchall() if row and row[0] is not None]

    # Удаляем ВСЕ брони на дату (пользовательские, админские, старые banquet)
    cursor.execute(
        """
        DELETE FROM reservations
        WHERE date = ?
        """,
        (selected_date,),
    )

    # Ставим "Банкет" на ВСЕ столы
    cursor.execute(
        """
        INSERT INTO reservations (user_id, table_id, people_count, date, time, name, phone)
        SELECT
            NULL,
            t.id,
            '1',
            ?,
            '',
            ?,
            ''
        FROM tables t
        ORDER BY t.number
        """,
        (selected_date, BANQUET_NAME),
    )

    conn.commit()
    conn.close()

    return affected_user_ids


def remove_banquet_for_date(selected_date: str):
    """Disable 'Банкет' for date.

    Removes only banquet-reservations, keeps real user reservations untouched.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        """
        DELETE FROM reservations
        WHERE date = ?
          AND user_id IS NULL
          AND name = ?
        """,
        (selected_date, BANQUET_NAME),
    )
    conn.commit()
    conn.close()

def init_table_statuses_table():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS table_statuses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            table_id INTEGER NOT NULL,
            status_date TEXT NOT NULL,
            status TEXT NOT NULL,
            UNIQUE(table_id, status_date),
            FOREIGN KEY(table_id) REFERENCES tables(id) ON DELETE CASCADE
        )
    """)

    conn.commit()
    conn.close()


def set_table_status_for_date(table_id: int, status_date: str, status: str):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO table_statuses (table_id, status_date, status)
        VALUES (?, ?, ?)
        ON CONFLICT(table_id, status_date)
        DO UPDATE SET status = excluded.status
    """, (table_id, status_date, status))

    conn.commit()
    conn.close()