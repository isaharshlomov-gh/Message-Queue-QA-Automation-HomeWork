# תשובות למטלת QA Automation

## משימה 1 – תכנון בדיקות

| # | תרחיש | מה נבדק | תוצאה צפויה | עדיפות |
|---|---|---|---|---|
| 1 | יצירת שיחה תקינה | POST עם externalId ו-customerId תקינים | 201 (או הקוד המוסכם בחוזה), מוחזר id חדש וסטטוס CREATED | High |
| 2 | externalId כפול | יצירת שיחה נוספת עם אותו externalId | 409 Conflict; לא נוצרת שיחה נוספת | High |
| 3 | אירוע סיום תקין ועיבוד אסינכרוני | שליחת CALL_COMPLETED ולאחר מכן polling ל-GET | 202 Accepted; בתוך 3 שניות הסטטוס COMPLETED | High |
| 4 | שליחה חוזרת של אותו eventId | שליחת אותו אירוע פעמיים לאותה שיחה | ניסיון ראשון מתקבל; השני מחזיר 200 ו-duplicate=true; נשמרת רשומה אחת | High |
| 5 | נתונים/משאב לא תקינים | durationSec חסר/לא תקין או שיחה לא קיימת | 400 עבור משך חסר/לא תקין; 404 עבור שיחה לא קיימת | Medium |

**שלוש הבדיקות הראשונות ל-CI:** יצירת שיחה תקינה, מניעת externalId כפול, ואירוע סיום עם מעבר ל-COMPLETED. הן מכסות את זרימת הליבה, מניעת כפילויות ברמת יצירת שיחה, ואת התהליך האסינכרוני המרכזי. בדיקת Idempotency של אירועים תתווסף ל-smoke suite בהקדם, משום שהיא קריטית במיוחד למערכת מבוססת תורים.

## משימה 2 – ביקורת ושיפור אוטומציה

### א. בעיות בבדיקה המקורית
1. אין בדיקה של תגובת ה-POST ליצירת השיחה; ייתכן שהיצירה נכשלה.
2. נעשה שימוש ב-`call-123` קשיח במקום במזהה שהוחזר בפועל.
3. אין שליחה של אירוע `CALL_COMPLETED`; לכן אין פעולה שיכולה להעביר את השיחה ל-COMPLETED.
4. `time.sleep(3)` הוא המתנה עיוורת: הוא עלול להאט את הבדיקה ועדיין לא להבטיח שהעיבוד הסתיים.
5. אין timeout מוגדר לבקשות HTTP ואין טיפול בחריגות רשת.
6. אין בדיקה של קוד HTTP, גוף התגובה או שדות חובה לפני שממשיכים.
7. ה-`assert` האחרון מכיל מרכאות עודפות/תחביר שגוי: `..."COMPLETED""`.
8. שימוש בנתונים קבועים עלול לגרום להתנגשות בין ריצות מקבילות ובין ריצות CI.

### ב. הפתרון
הקוד בפרויקט משתמש ב-`requests` וב-`pytest`. מזהה השיחה נלקח מתגובת היצירה. אחרי שליחת האירוע מתבצע polling עד לקבלת `COMPLETED`, עם timeout מוגבל וטיפול בתגובת HTTP לא תקינה.

### ג. בדיקות שליליות נוספות
מומשו בדיקות עבור:
- externalId כפול – 409.
- durationSec שלילי – 400.
- שיחה לא קיימת – 404.
- אותו eventId פעמיים – תשובה שנייה עם `duplicate=true` וספירה של הוספה יחידה.
- timeout כאשר השיחה נשארת CREATED.
- תגובת 503 במהלך polling.

**מה Mock ומה דורש שירות אמיתי?**
ה-Mock מדמה את קודי התגובה, מזהה השיחה הדינמי, התקדמות סטטוס אסינכרונית, כפילות eventId ושמירת אירוע יחיד. בדיקות אלה מאמתות את לוגיקת האוטומציה ואת ציפיות החוזה, אך לא את התשתית. כדי להוכיח Idempotency אמיתי נדרשת בדיקת אינטגרציה מול Broker, Consumer ו-DB אמיתיים, כולל בדיקת מספר הרשומות לאחר retries. כדי להוכיח עמידה ב-SLA של 3 שניות יש למדוד מול שירות QA אמיתי ולתעד זמני קבלה/עיבוד.

## משימה 3 – SQL ואיכות נתונים

### 1. איתור אירועים כפולים לפי call_id + event_id
```===sql===
SELECT
    call_id,
    event_id,
    COUNT(*) AS duplicate_count
FROM call_events
GROUP BY call_id, event_id
HAVING COUNT(*) > 1;
```
התוצאה בדוגמה: `call_id=101`, `event_id='ev-7'`, מספר רשומות 2.

**סיבות אפשריות:** ה-Consumer טיפל באותו message יותר מפעם אחת ללא Idempotency; מנגנון retry פרסם/עיבד שוב; אין unique constraint מתאים; או שהכנסת הרשומה ועדכון מצב ההודעה לא בוצעו באופן אטומי.

### 2. שיחות COMPLETED ללא אירוע CALL_COMPLETED
```sql
SELECT c.id, c.status
FROM calls AS c
WHERE c.status = 'COMPLETED'
  AND NOT EXISTS (
      SELECT 1
      FROM call_events AS e
      WHERE e.call_id = c.id
        AND e.event_type = 'CALL_COMPLETED'
  );
```
**סיבות אפשריות:** סטטוס השיחה עודכן ללא שמירת האירוע; כשל/אובדן הודעה; מחיקה או כשל כתיבה בטבלת האירועים; או חוסר עקביות עקב transaction שאינו אטומי. יש לוודא שהשמות `calls`, `call_events`, `event_type` ו-`call_id` תואמים לסכמה בפועל.

## משימה 4 – ניתוח לוגים ודיווח באג

### 1. התקלה
האירוע `ev-7` הוכנס פעמיים לטבלה: `row=501` וגם `row=502`, למרות שמדובר באותו אירוע. זו הפרת Idempotency/כפילות נתונים. ה-GET מציג COMPLETED, אך אין בכך הוכחה שהאירוע נשמר פעם אחת בלבד.

### 2. שתי סיבות אפשריות – השערות לבדיקה
- ה-Producer ביצע retry לאחר timeout, אף שההודעה הראשונה כבר פורסמה בהצלחה; ייתכן שה-timeout התרחש אחרי שה-Broker קיבל את ההודעה אך לפני שהאישור חזר.
- ה-Consumer אינו מבצע deduplication אטומי לפי `call_id + event_id`, או שהבדיקה וההכנסה אינן מוגנות מפני race condition/עיבוד מקביל.

הלוגים מוכיחים שהיו שני ניסיונות publish ושתי הכנסות. הם **אינם מוכיחים** לבדם האם שני ה-publish הגיעו ל-Broker, האם מדובר בשני messages נפרדים, או מהו הרכיב המדויק שגרם לכפילות.

### 3. שחזור ובדיקה אוטומטית
1. ליצור שיחה חדשה עם מזהה ייחודי.
2. לשלוח אירוע סיום יחיד עם eventId ידוע.
3. להזריק/לדמות timeout של אישור ה-publish אחרי שה-Broker קיבל את ההודעה, כך שה-Producer יבצע retry.
4. להמתין לעיבוד התור.
5. לבדוק ב-DB שקיימת רשומה אחת בלבד עבור `(call_id, event_id)`.
6. לבדוק שהשיחה מגיעה ל-COMPLETED פעם אחת ושהאירוע הכפול מדווח כ-duplicate או נבלם.
7. להריץ מספר פעמים ובמקביל כדי לחשוף race condition.

ב-Mock אפשר לבדוק שהאוטומציה מצפה לתוצאה idempotent, אך הזרקת כשל אמיתי ל-Producer/Broker ובדיקת DB מחייבות סביבת אינטגרציה.

### 4. דיווח Jira

**Title:** Duplicate CALL_COMPLETED event rows created after publish retry

**Steps to Reproduce:**
1. Create a call and capture its call ID.
2. Send a `CALL_COMPLETED` event with `eventId=ev-7`.
3. Cause/observe a timeout on the first queue publish acknowledgement.
4. Allow the producer retry and consumer processing to complete.
5. Query `call_events` by the call ID and event ID.

**Expected Result:** The event is persisted exactly once for the `(call_id, event_id)` key. A repeated delivery is treated idempotently.

**Actual Result:** Two rows are inserted for the same event: row 501 and row 502. The call GET endpoint returns `COMPLETED`.

**Evidence:**
```text
API POST eventId=ev-7 status=202
QUEUE publish ev-7 attempt=1 timeout
QUEUE publish ev-7 attempt=2 success
CONSUMER ev-7 inserted row=501
CONSUMER ev-7 inserted row=502
API GET call=101 status=COMPLETED
```
**Evidence-based note:** Duplicate inserts and two publish attempts are directly visible in the logs. The exact root cause (producer duplicate publish vs consumer deduplication/race condition) remains a hypothesis pending tracing and DB/Broker inspection.

## משימה 5 – שימוש ביקורתי ב-AI

### Prompt
> Act as a senior QA automation engineer. Design a robust automated test for duplicate delivery of the same CALL_COMPLETED event in a REST API backed by a Message Queue. The API accepts POST /api/v1/calls/{id}/events with eventId, type and durationSec. The first request should return 202; a repeated eventId should return 200 with duplicate=true. The event must be persisted exactly once and the call status should become COMPLETED within 3 seconds. Provide a Python pytest example, explain how to avoid fixed sleeps, cover retry/consumer race conditions, and clearly distinguish what can be validated with HTTP mocks from what requires a real broker, consumer and database. Do not assume undocumented API behavior.

### ההצעה המרכזית שהתקבלה
לשלוח את אותו `eventId` פעמיים לאותה שיחה, לוודא שהבקשה הראשונה מתקבלת, שהשנייה מסומנת ככפולה, ולבדוק בסוף שקיימת רשומת DB אחת בלבד. להשתמש ב-polling עם deadline במקום `sleep` קבוע. בנוסף, לבדוק מסירה חוזרת עקב retry ועיבוד מקביל.

### ביקורת עצמאית על הצעת ה-AI
בדיקת HTTP כפולה אינה מספיקה להוכחת Exactly Once ב-DB: ייתכן שה-API מחזיר `duplicate=true` אך ה-Consumer עדיין יוצר כפילויות. יש להוסיף בדיקת DB לאחר התייצבות התור, וכן בדיקת race שבה שתי מסירות מגיעות במקביל. יש להבהיר אם ייחודיות `eventId` היא גלובלית או scoped ל-`call_id`; במבחן זה נבחר הצירוף `call_id + event_id` בהתאם למשימת SQL.

## משימה 6 – CI/CD ובדיקת עומסים

### שילוב ב-GitLab CI
- להגדיר pipeline עם שלבים `install`, `unit/mock-tests`, `integration-tests` ו-`report`.
- בכל Pull/Merge Request להריץ בדיקות מהירות ויציבות: יצירה תקינה, externalId כפול, ולידציה של אירוע ו-Idempotency.
- להשתמש ב-variables כגון `BASE_URL`, `HTTP_TIMEOUT` ו-`TEST_ENV`; סודות יישמרו ב-CI Variables ולא בקוד.
- בדיקות Mock ירוצו בכל PR. בדיקות Integration מול Broker ו-DB ירוצו בסביבת QA ייעודית, עם נתונים ייחודיים וניקוי נתונים.
- לשמור JUnit XML כ-artifact כדי להציג תוצאות, כישלונות וזמן ריצה.

דוגמת `.gitlab-ci.yml`:
```yaml
image: python:3.11

stages:
  - test

variables:
  PIP_CACHE_DIR: "$CI_PROJECT_DIR/.cache/pip"

cache:
  paths:
    - .cache/pip

qa_tests:
  stage: test
  before_script:
    - pip install -r requirements.txt
  script:
    - pytest --junitxml=report.xml
  artifacts:
    when: always
    reports:
      junit: report.xml
    paths:
      - report.xml
```

### תכנון בדיקת עומס – 100 משתמשים במקביל
להשתמש ב-k6 או Locust ולבנות תרחיש מדורג: ramp-up הדרגתי עד 100 משתמשים, ביצוע יצירת שיחה, שליחת אירוע, polling עד COMPLETED, ולאחר מכן ramp-down. להשתמש במזהים ייחודיים לכל משתמש/איטרציה. להגדיר משך בדיקה, קצב הגעה ומשך ramp-up לפי דרישות המוצר, ולא להניח ש-100 משתמשים שווים ל-100 בקשות בשנייה.

**מדדים:**
- Throughput: בקשות לשנייה ומספר אירועים לשנייה.
- Latency: p50, p95, p99 לכל endpoint.
- Error rate: שיעור 4xx/5xx ו-timeouts.
- זמן מקבלת 202 ועד COMPLETED, כולל אחוז האירועים שהושלמו בתוך 3 שניות.
- Queue depth, consumer lag, retries ו-dead-letter messages.
- CPU, זיכרון, חיבורי DB וזמני שאילתות.
- מספר כפילויות אירועים ואימות שאין אובדן הודעות.

יש לקבוע thresholds לפני הבדיקה, להריץ baseline ולאחר מכן עומס מדורג, ולבדוק התאוששות לאחר הורדת העומס.
