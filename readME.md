# CENG454 — Electric Vehicle (EV) Charging Station Management System

PostgreSQL 19, Python (`psycopg` v3, `bcrypt`) ve Streamlit kullanılarak geliştirilen Elektrikli Araç (EV) Şarj İstasyonu Yönetim Sistemi veritabanı ve arka uç altyapısı.

---

## 1. Proje Dosya Yapısı

```text
DB_EV/
├── schema.sql          # DDL: Tablolar, ALTER TABLE, Indexler, View, Stored Procedure ve Trigger
├── db_service.py       # Uygulama çekirdek fonksiyonları (DB bağlantısı, auth, DML/transaction akışları)
├── run_mock.py         # [GEÇİCİ TEST DOSYASI] Şemayı sıfırlayıp mock veri basan test betiği (canlıda silinecek)
├── .env                # Lokal PostgreSQL bağlantı bilgileri (Git'e eklenmez)
├── .gitignore          # .venv, .env ve __pycache__ hariç tutma kuralları
└── README.md           # Kurulum, şema özeti ve geliştirme rehberi
```

> **Önemli Not (`run_mock.py`):** `run_mock.py` yalnızca veritabanı şemasını, trigger'ları ve view'leri doğrulamak için oluşturulmuş geçici bir test betiğidir; içinde tabloları sıfırlayan `TRUNCATE ... CASCADE` komutu bulunur. Gerçek Streamlit arayüzü ve DML akışları entegre edildiğinde **`run_mock.py` projeden kaldırılacaktır**; uygulama doğrudan `db_service.py` modülünü kullanacaktır.

---

## 2. Kurulum Rehberi (macOS & Windows)

### Adım 1: PostgreSQL 19 Kurulumu ve Veritabanı Oluşturma

#### A) macOS İçin Kurulum
1. [Postgres.app](https://postgresapp.com) üzerinden **Postgres.app with PostgreSQL 19** sürümünü indirip `Applications` klasörüne taşıyın, açın ve **Initialize / Start** butonuna basın.
2. Terminalde `psql` komutunu tanıtın:
   ```bash
   echo 'export PATH="/Applications/Postgres.app/Contents/Versions/latest/bin:$PATH"' >> ~/.zshrc
   source ~/.zshrc
   ```
3. Veritabanını oluşturun (gerekirse şifre atayın):
   ```bash
   psql postgres -c "CREATE DATABASE ev_charging;"
   psql postgres -c "ALTER USER <mac_kullanici_adin> WITH PASSWORD '<sifren>';"
   ```

#### B) Windows İçin Kurulum
1. Resmi [PostgreSQL Windows İndirme Sayfası](https://www.postgresql.org/download/windows/) (EDB Installer) üzerinden **PostgreSQL 19** kurulum dosyasını indirip çalıştırın.
2. Kurulum sihirbazında `postgres` süper kullanıcısı için bir **şifre** belirleyin (bu şifreyi `.env` dosyasında kullanacaksınız), port olarak varsayılan `5432` değerini bırakın.
3. Kurulum bittikten sonra Başlat menüsünden **SQL Shell (psql)** veya **pgAdmin 4** açın:
   * **SQL Shell (psql)** üzerinden Enter tuşlarıyla geçip kurulumda belirlediğiniz şifreyi girin ve veritabanını oluşturun:
     ```sql
     CREATE DATABASE ev_charging;
     ```
   * *(İsteğe bağlı)* Windows PowerShell/CMD üzerinden doğrudan `psql` kullanmak isterseniz `C:\Program Files\PostgreSQL\19\bin` yolunu Sistem Ortam Değişkenleri (`PATH`) içine ekleyebilirsiniz.

---

### Adım 2: Python Sanal Ortamı (`venv`) ve Paketler

Proje klasörünün (`DB_EV`) içine girip işletim sisteminize uygun komutları çalıştırın:

#### macOS / Linux Terminal
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install "psycopg[binary]" bcrypt python-dotenv streamlit tabulate
```

#### Windows (PowerShell veya CMD)
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install "psycopg[binary]" bcrypt python-dotenv streamlit tabulate
```
*(PowerShell'de script çalıştırma izni hatası alırsanız önce `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` komutunu çalıştırın.)*

---

### Adım 3: `.env` Dosyasının Oluşturulması

Proje kök dizininde `.env` adında bir dosya oluşturun ve kendi lokal PostgreSQL 19 bilgilerinizi yazın (`.env` dosyası `.gitignore` içinde olduğu için repoya gönderilmez):

```env
DB_NAME=ev_charging
DB_USER=postgres
DB_PASSWORD=kurulumda_belirledigin_sifre
DB_HOST=localhost
DB_PORT=5432
```
*(macOS Postgres.app kullanıyorsanız `DB_USER` genellikle macOS kullanıcı adınızdır; Windows EDB kurulumunda ise varsayılan kullanıcı `postgres`tir.)*

---

### Adım 4: Şemayı Kurma ve Doğrulama

`.venv` aktifken geçici test betiğini çalıştırarak `schema.sql` yapısının kurulduğunu ve trigger/view akışlarının çalıştığını doğrulayabilirsiniz:

```bash
python run_mock.py
```

Tabloları terminalden kontrol etmek için:
```bash
psql -U postgres -d ev_charging
```
İçeride kullanılabilecek temel komutlar:
* `\dt` — Tabloları listeler.
* `\dv` — View'leri listeler.
* `\df` — Stored Procedure ve Trigger fonksiyonlarını listeler.
* `\q` — `psql` ekranından çıkar.

---

## 3. Veritabanı Şeması ve Nesneler (PostgreSQL 19)

### Tablolar (`public` şeması)

| Tablo Adı | Sütunlar ve Kısıtlar | Açıklama |
| :--- | :--- | :--- |
| **`customers`** | `customer_id` (PK), `full_name`, `email` (UNIQUE), `phone`, `password_hash`, `balance` (`>= 0`), `created_at` | Sisteme kayıtlı müşteriler, bakiye ve hashlenmiş şifre bilgisi |
| **`vehicles`** | `vehicle_id` (PK), `customer_id` (FK $\rightarrow$ `customers`), `license_plate` (UNIQUE), `model`, `battery_capacity_kwh`, `connector_type` | Müşterilere ait araçlar ve uyumlu soket tipleri |
| **`chargers`** | `charger_id` (PK), `location`, `model`, `connector_type`, `power_kw`, `cost_per_kwh`, `status`, `last_maintenance_date`, `next_maintenance_date` | Şarj üniteleri, birim tarifeler, durum ve bakım tarihleri |
| **`reservations`** | `reservation_id` (PK), `customer_id` (FK), `vehicle_id` (FK), `charger_id` (FK), `reserved_start`, `reserved_end`, `status` | Zaman aralığı kontrollü şarj rezervasyonları |
| **`sessions`** | `session_id` (PK), `reservation_id` (FK, UNIQUE), `customer_id` (FK), `vehicle_id` (FK), `charger_id` (FK), `start_time`, `end_time`, `duration_minutes`, `energy_kwh`, `applied_tariff`, `total_cost`, `payment_status`, `solar_battery_kwh` | Şarj seansları, kullanılan enerji kırılımı ve ödeme durumu |
| **`invoices`** | `invoice_id` (PK), `session_id` (FK, UNIQUE), `customer_id` (FK), `amount`, `issued_at` | Seans tamamlandığında trigger tarafından otomatik oluşturulan faturalar |
| **`solar_panels`** | `panel_id` (PK), `location`, `capacity_kw`, `current_output_kw`, `status`, `last_maintenance_date` | İstasyon bazlı güneş paneli üretim takibi |
| **`battery_storage`** | `battery_id` (PK), `location`, `capacity_kwh`, `current_charge_kwh` (`<= capacity_kwh`), `status`, `updated_at` | İstasyon bazlı batarya depolama ve doluluk takibi |

### View, Index, Stored Procedure ve Trigger Nesneleri

| Nesne Türü | Nesne Adı | Görevi |
| :--- | :--- | :--- |
| **View** | `v_monthly_customer_revenue` | Ödemesi tamamlanan (`PAID`) seansları müşteri ve ay bazında gruplayarak toplam kWh ve geliri raporlar. |
| **Index** | `idx_sessions_start_time` | Tarih aralığı ve yoğun saat sorgularını hızlandırmak için `sessions(start_time)` üzerinde tanımlı B-Tree index. |
| **Index** | `idx_sessions_customer_id` | Müşteri bazlı seans sorguları ve `JOIN` işlemlerini hızlandırır. |
| **Index** | `idx_chargers_connector_status` | Araca uygun boş şarj cihazı (`connector_type`, `status`) sorgularını hızlandırır. |
| **Procedure** | `calculate_session_cost(p_session_id)` | Seansın `energy_kwh` değeri ile tarifeyi çarparak `total_cost` ve `end_time` alanlarını günceller. |
| **Trigger** | `trg_create_invoice` (`fn_create_invoice_on_session_finish`) | `sessions` tablosunda `end_time` ve `total_cost` güncellendiği anda `invoices` tablosuna otomatik fatura kaydı oluşturur. |

---

## 4. Kullanıcı ve Şifre Yönetimi Mimarisi

Projede iki farklı seviyede kullanıcı/şifre mekanizması bulunur:

1. **Veritabanı Sunucu Kullanıcısı (PostgreSQL Role — `.env`):**
   * Python uygulamasının PostgreSQL 19 motoruna bağlanmak için kullandığı teknik hesaptır (`DB_USER` ve `DB_PASSWORD`).
   * Şifreler kaynak koda yazılmaz; her geliştiricinin kendi lokal `.env` dosyasından `python-dotenv` ile okunur.
2. **Uygulama Müşteri Şifreleri (`customers.password_hash` — `bcrypt`):**
   * Streamlit arayüzünden kayıt olan son kullanıcılar için veritabanında ayrı bir PostgreSQL rolü açılmaz; tüm müşteriler `customers` tablosunda tutulur.
   * Kullanıcı şifreleri **hiçbir zaman düz metin (plain text) olarak saklanmaz**. `db_service.py` içindeki `hash_password()` fonksiyonu `bcrypt` algoritması ile otomatik salt üreterek şifreyi hash'ler (`$2b$12$...`) ve veritabanına yalnızca bu hash yazılır.
   * Giriş (`login_customer`) ve şifre güncelleme (`change_customer_password`) işlemlerinde düz metin şifre doğrudan karşılaştırılmaz; `verify_password()` (`bcrypt.checkpw`) ile doğrulanır ve şifre değiştiğinde yeni hash `UPDATE customers SET password_hash = ...` sorgusuyla güncellenir.