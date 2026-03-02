import psycopg2

def create_db(conn):
    """
    Создаёт таблицы clients и phones, если они не существуют.
    """
    with conn.cursor() as cur:
        # Таблица клиентов
        cur.execute("""
            CREATE TABLE IF NOT EXISTS clients (
                id SERIAL PRIMARY KEY,
                first_name VARCHAR(50) NOT NULL,
                last_name VARCHAR(50) NOT NULL,
                email VARCHAR(100) UNIQUE NOT NULL
            );
        """)
        # Таблица телефонов (связь многие к одному)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS phones (
                id SERIAL PRIMARY KEY,
                client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                phone VARCHAR(20) NOT NULL
            );
        """)
        # Индекс для быстрого поиска по телефону
        cur.execute("CREATE INDEX IF NOT EXISTS idx_phones_phone ON phones(phone);")
    conn.commit()

def add_client(conn, first_name, last_name, email, phones=None):
    """
    Добавляет нового клиента. Если передан список phones, добавляет все телефоны.
    Возвращает id нового клиента.
    """
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO clients (first_name, last_name, email)
            VALUES (%s, %s, %s)
            RETURNING id;
        """, (first_name, last_name, email))
        client_id = cur.fetchone()[0]
        if phones:
            for phone in phones:
                cur.execute("""
                    INSERT INTO phones (client_id, phone)
                    VALUES (%s, %s);
                """, (client_id, phone))
    conn.commit()
    return client_id

def add_phone(conn, client_id, phone):
    """
    Добавляет телефон существующему клиенту.
    """
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO phones (client_id, phone)
            VALUES (%s, %s);
        """, (client_id, phone))
    conn.commit()

def change_client(conn, client_id, first_name=None, last_name=None, email=None, phones=None):
    """
    Изменяет данные клиента.
    Если переданы first_name, last_name или email — обновляются соответствующие поля.
    Если передан phones (список), то все старые телефоны клиента заменяются на новые.
    Если phones — пустой список, все телефоны удаляются.
    """
    with conn.cursor() as cur:
        # Обновление персональных данных
        if first_name is not None or last_name is not None or email is not None:
            # Получаем текущие значения, чтобы не затирать NULL
            cur.execute("SELECT first_name, last_name, email FROM clients WHERE id = %s;", (client_id,))
            cur_first, cur_last, cur_email = cur.fetchone()
            new_first = first_name if first_name is not None else cur_first
            new_last = last_name if last_name is not None else cur_last
            new_email = email if email is not None else cur_email
            cur.execute("""
                UPDATE clients
                SET first_name = %s, last_name = %s, email = %s
                WHERE id = %s;
            """, (new_first, new_last, new_email, client_id))

        # Обновление телефонов, если передан параметр phones
        if phones is not None:
            # Удаляем старые телефоны
            cur.execute("DELETE FROM phones WHERE client_id = %s;", (client_id,))
            # Добавляем новые
            for phone in phones:
                cur.execute("""
                    INSERT INTO phones (client_id, phone)
                    VALUES (%s, %s);
                """, (client_id, phone))
    conn.commit()

def delete_phone(conn, client_id, phone):
    """
    Удаляет конкретный телефон у клиента.
    """
    with conn.cursor() as cur:
        cur.execute("""
            DELETE FROM phones
            WHERE client_id = %s AND phone = %s;
        """, (client_id, phone))
    conn.commit()

def delete_client(conn, client_id):
    """
    Удаляет клиента и все его телефоны (каскадно).
    """
    with conn.cursor() as cur:
        cur.execute("DELETE FROM clients WHERE id = %s;", (client_id,))
    conn.commit()

def find_client(conn, first_name=None, last_name=None, email=None, phone=None):
    """
    Ищет клиентов по имени, фамилии, email или телефону.
    Возвращает список словарей с полями id, first_name, last_name, email, phones (список телефонов).
    """
    # Строим базовый запрос на клиентов с учётом фильтров
    conditions = []
    params = []

    if first_name:
        conditions.append("c.first_name = %s")
        params.append(first_name)
    if last_name:
        conditions.append("c.last_name = %s")
        params.append(last_name)
    if email:
        conditions.append("c.email = %s")
        params.append(email)

    # Если ищем по телефону, добавляем условие через EXISTS или JOIN.
    # Проще сначала найти id клиентов через phones, а потом присоединить остальное.
    client_ids = None
    if phone:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT client_id FROM phones WHERE phone = %s;", (phone,))
            rows = cur.fetchall()
            client_ids = [row[0] for row in rows] if rows else []
        if not client_ids:
            return []  # нет ни одного клиента с таким телефоном

    # Формируем окончательный запрос для получения клиентов
    base_query = "SELECT c.id, c.first_name, c.last_name, c.email FROM clients c"
    if client_ids is not None:
        # Добавляем фильтр по списку id
        placeholders = ','.join(['%s'] * len(client_ids))
        conditions.append(f"c.id IN ({placeholders})")
        params.extend(client_ids)

    where_clause = " AND ".join(conditions) if conditions else "TRUE"

    query = f"{base_query} WHERE {where_clause} ORDER BY c.id;"

    with conn.cursor() as cur:
        cur.execute(query, params)
        clients_rows = cur.fetchall()

    if not clients_rows:
        return []

    # Для каждого клиента получаем список телефонов
    result = []
    for row in clients_rows:
        client_id, fname, lname, email_val = row
        with conn.cursor() as cur:
            cur.execute("SELECT phone FROM phones WHERE client_id = %s ORDER BY id;", (client_id,))
            phones = [r[0] for r in cur.fetchall()]
        result.append({
            'id': client_id,
            'first_name': fname,
            'last_name': lname,
            'email': email_val,
            'phones': phones
        })

    return result

