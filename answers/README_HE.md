# מטלת QA Automation – Calls API ו-Message Queue

## מבנה הפרויקט
- `src/api_client.py` – לקוח REST קטן, טיפול ב-timeout ובדיקת תגובות.
- `tests/test_calls_mock.py` – בדיקות חוזה ואינטגרציה מדומות באמצעות `responses`.
- `tests/conftest.py` – הגדרות `BASE_URL` ויצירת מזהים ייחודיים.
- `answers/ANSWERS_HE.md` – תשובות למשימות התכנון, SQL, לוגים, AI, CI ועומסים.

## דרישות מקדימות
Python 3.10 ומעלה.

## התקנה והרצה – Windows
```bat
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m pytest
```

## הרצה מול שירות אמיתי
ברירת המחדל היא בדיקות HTTP Mock, שאינן דורשות Backend.
לבדיקות מול שירות אמיתי יש לכתוב/להפעיל בדיקות integration ייעודיות המשתמשות ב-`BASE_URL`.
לדוגמה ב-CMD:
```bat
set BASE_URL=https://qa-calls.example.test
python -m pytest -m integration
```
אין להריץ בדיקות מול Production. יש להשתמש בסביבת QA מבודדת ובנתונים ייחודיים.

## הנחות ומגבלות
1. חוזה התרגיל אינו חד-משמעי לגבי קוד HTTP של יצירת שיחה. בדוגמה נבחר `201 Created`(יש להתאים ל-`200` אם זה החוזה הרשמי).
2. `durationSec` נחשב מספר חיובי. אם החוזה מאפשר אפס, יש לעדכן את בדיקת הגבול.
3. בדיקת ה-Mock מדמה תגובות API, עיכוב בעיבוד ותוצאת Idempotency. היא אינה מוכיחה שה-Message Broker, ה-Consumer, בסיס הנתונים או מנגנון ה-transaction בפועל תקינים.
4. בדיקת זמן של עד 3 שניות נבדקת מול שירות אמיתי בלבד; סביבת Mock מאמתת את מנגנון ה-polling ולא ביצועי מערכת אמיתית.
5. יש לוודא מול מפתחי ה-API האם `eventId` ייחודי גלובלית או רק בתוך `call_id`, ומהו קוד התגובה המדויק לאירוע כפול.
