import json
import math
from random import random
import sqlite3
from selenium.webdriver import Chrome
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time

import undetected_chromedriver as uc

DB_PATH = r"C:\\Users\\emman\\Zotero\\zotero.sqlite"
CHAT_GPT_URL: str = "https://chatgpt.com/"

driver: Chrome


def execute_query(query):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        cursor.execute(query)

        results = cursor.fetchall()

        return results
    except sqlite3.Error as e:
        print(f"SQLite error: {e}")
        return None
    finally:
        if conn:
            conn.close()

def retrieve_books():
    rows = execute_query("""
        with authors as (
            select itemID, GROUP_CONCAT(lastName || ' ' || firstName,', ') as authors
            from creators c
            join itemCreators ic
                on c.creatorID = ic.creatorID
                group by itemID
        )
        select i.itemID, value as title, authors
        from items i
        join itemData id
            on i.itemID = id.itemID
            and id.fieldID = 1
        join itemDataValues idv
            on id.valueID = idv.valueID
        left join authors a
            on i.itemID = a.itemID
        left join collectionItems colit
            on i.itemID = colit.itemID
        left join collections col
            on colit.collectionID = col.collectionID
        left join collections pc
            on col.parentCollectionID = pc.collectionID
        left join collections ppc
            on pc.parentCollectionID = ppc.collectionID
		left join itemCustomData icd
			on i.itemID = icd.itemID
		where icd.grade is null
		limit 10;
    """)
    return rows

def build_prompt(books: list[tuple]) -> str:
    prompt = "Consider the following list of books:\n"
    for row in books:
        itemID, title, authors = row
        prompt += f"{itemID}. {title} {'- ' + authors if authors != None else ''}\n"
    prompt += """
        For each one:
        -give a grade from 1 to 10 with 1 decimal digit precision (field "grade");
        -write the main scopes/environments (schools, colleges, firms and so on) the book is used in (field "used_in");
        -give a score from 1 to 10 with 1 decimal digit precision related to the use/diffusion in the relevant contexts (schools, colleges, firms and so on) (field "use_diffusion_score");
        -assign a difficulty level (beginner/intermediate/advanced) (field "difficulty_level");
        -write the main topic (field "main_topic");
        -assign up to 10 tags with the main topics (field "tags"); use only lowercase words with underscores instead of spaces;
        -add a list of any propedeutical topics (field "propedeutical_topics");
        -write a short summary in bullet point format (field "summary");
        -write pros and cons in bullet point format ("pros" and "cons" fields).
        Provide the output in JSON format. Use the list number as "itemID" in the output records. Use just a JSON array, don't wrap in any fields.
    """
    return prompt

def get_json_from_page(prompt_text: str) -> list[object]:
    options = uc.ChromeOptions()
    driver = uc.Chrome(options=options) 

    driver.get(CHAT_GPT_URL)

    json_text: str = ""

    # 1. Find the prompt textarea element
    # The original JS used a CSS selector. We'll use By.CSS_SELECTOR.
    # The element is likely expected to be interactable, so a wait is good practice.
    try:
        prompt_textarea = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, '#prompt-textarea'))
        )

        # 2. Set the text and trigger an input event
        # In Selenium, setting the text is usually done with .send_keys().
        prompt_textarea.clear()
        prompt_textarea.send_keys(prompt_text)

        # 3. Simulate pressing 'Enter' to submit the prompt
        # The Keys.ENTER constant simulates the keydown event chain.
        prompt_textarea.send_keys(Keys.ENTER)

        # Wait for the chat response to complete
        time.sleep(40)

        target = driver.find_element(By.CSS_SELECTOR, 'code.language-json')
        json_text = target.get_attribute("innerText")
    except Exception as e:
        print(e)
    finally:
        try:
            driver.quit()
        except:
            pass

    try:
        return json.loads(json_text)
    except json.JSONDecodeError as e:
        print("Error parsing JSON:", e)
        print("Received text:", json_text)
        return list()

def join_list_as_text(value: list[str]) -> str:
    return "\n".join(value)

def insert_record(record):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("""
        INSERT OR REPLACE INTO itemCustomData (
            itemId, grade, usedIn, useDiffusionScore, difficultyLevel,
            mainTopic, tags, propedeuticalTopics, summary, pros, cons
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        record.get("itemID"),
        record.get("grade"),
        join_list_as_text(record.get("used_in")),
        record.get("use_diffusion_score"),
        record.get("difficulty_level"),
        record.get("main_topic"),
        join_list_as_text(record.get("tags")),
        join_list_as_text(record.get("propedeutical_topics")),
        join_list_as_text(record.get("summary")),
        join_list_as_text(record.get("pros")),
        join_list_as_text(record.get("cons")),
    ))

    conn.commit()
    conn.close()

if __name__ == "__main__":
    for x in range(200):
        books = retrieve_books()
        prompt_text = build_prompt(books)
        data = get_json_from_page(prompt_text.replace("\n", " "))

        for record in data:
            insert_record(record)
        time.sleep(math.floor(random()*10))