-- Koz veritabanı tabloları. SSMS'te Coz veritabanı seçiliyken bir kez çalıştırılır.
-- Yeni kurulumda sadece bu dosya yeterli. giris_tablolari.sql eski kurulumu güncellemek içindir.

-- Kullanıcı hesapları. Şifrenin kendisi tutulmaz, tuzlu özeti (PBKDF2) tutulur.
CREATE TABLE Kullanicilar (
    Id INT IDENTITY(1,1) PRIMARY KEY,
    OlusturmaZamani DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    Ad NVARCHAR(100) NOT NULL,
    Eposta NVARCHAR(200) NOT NULL UNIQUE,
    SifreTuz CHAR(32) NOT NULL,
    SifreOzeti CHAR(64) NOT NULL,
    Yas INT NULL,                     -- Hesabım'daki isteğe bağlı bilgiler
    Sehir NVARCHAR(100) NULL
);

-- Giriş anahtarları. Çıkış yapınca satır silinir.
CREATE TABLE Oturumlar (
    AnahtarOzeti CHAR(64) PRIMARY KEY,
    KullaniciId INT NOT NULL REFERENCES Kullanicilar(Id),
    OlusturmaZamani DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);

-- Her /analiz isteği ve modelin döndürdüğü rapor
CREATE TABLE Analizler (
    Id INT IDENTITY(1,1) PRIMARY KEY,
    OlusturmaZamani DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    Aciklama NVARCHAR(MAX) NOT NULL,  -- sadece fotoğraf gönderildiyse boş
    FotoVar BIT NOT NULL,
    SoruCevaplar NVARCHAR(MAX) NULL,  -- soru turu yapıldıysa sorular ve cevaplar (JSON)
    Kategori NVARCHAR(20) NULL,
    Acil BIT NOT NULL,
    SoruSoruldu BIT NOT NULL,         -- needs_more_info
    Oneri NVARCHAR(20) NULL,
    Zorluk INT NULL,
    Rapor NVARCHAR(MAX) NOT NULL,     -- modelin tam cevabı (JSON)
    KullaniciId INT NULL REFERENCES Kullanicilar(Id)  -- girişsiz analizlerde boş
);

-- Kullanıcıların "Bu fiyatı havuza ekle" ile girdiği fiyatlar. İsimsiz: kullanıcıya bağlanmaz.
CREATE TABLE Fiyatlar_Kullanici (
    Id INT IDENTITY(1,1) PRIMARY KEY,
    EklenmeZamani DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    IsTuru NVARCHAR(30) NOT NULL,        -- laminat_parke, fayans, ic_kapi ...
    Paket NVARCHAR(20) NOT NULL,         -- ekonomik | orta | iyi
    Miktar DECIMAL(10, 2) NOT NULL,
    Birim NVARCHAR(10) NOT NULL,         -- m2 | adet
    FiyatTemeli NVARCHAR(20) NOT NULL,   -- sadece_iscilik | malzeme_dahil
    Toplam INT NOT NULL,                 -- TL, kullanıcının yazdığı gibi
    Kdv NVARCHAR(15) NOT NULL,           -- dahil | haric | belirtilmemis
    Ekler NVARCHAR(300) NOT NULL DEFAULT '',  -- toplama dahil ek kalem anahtarları, virgülle
    Ilce NVARCHAR(30) NOT NULL,
    Tarih DATE NOT NULL,                 -- fiyatın tarihi (teklif ya da anlaşma günü)
    Kaynak NVARCHAR(20) NOT NULL,        -- teklif | anlasma_ozeti
    Karar NVARCHAR(15) NULL              -- teklifin kararı, sadece "normal" teklif ortancaya girer
);
CREATE INDEX IX_Fiyatlar_Kullanici_IsTuru_Tarih ON Fiyatlar_Kullanici (IsTuru, Tarih);

-- Giriş yapan kullanıcının yeni iş raporları ve kontrol ettiği teklifler. Girişsiz raporlar kaydedilmez.
CREATE TABLE YeniIsler (
    Id INT IDENTITY(1,1) PRIMARY KEY,
    OlusturmaZamani DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    KullaniciId INT NOT NULL REFERENCES Kullanicilar(Id),
    Aciklama NVARCHAR(MAX) NOT NULL,        -- kullanıcının yazdığı, sadece fotoğraf gönderildiyse boş
    IsTuru NVARCHAR(30) NOT NULL,
    Baslik NVARCHAR(100) NOT NULL,          -- "Laminat parke", tablo dışı işte raporun iş adı
    Paket NVARCHAR(20) NULL,                -- seçili paket, tablo dışı işte boş
    Rapor NVARCHAR(MAX) NOT NULL,           -- ekranda gösterilen rapor (JSON)
    Teklifler NVARCHAR(MAX) NOT NULL DEFAULT '[]'  -- kontrol edilen teklifler (JSON, en fazla 3)
);
CREATE INDEX IX_YeniIsler_KullaniciId ON YeniIsler (KullaniciId);

-- Giriş yapan kullanıcının "Anlaşmayı kaydet" ile sakladığı anlaşmalar. Ek iş kontrolü ve teslim bunlardan açılır.
CREATE TABLE Anlasmalar (
    Id INT IDENTITY(1,1) PRIMARY KEY,
    OlusturmaZamani DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    KullaniciId INT NOT NULL REFERENCES Kullanicilar(Id),
    IsTuru NVARCHAR(30) NOT NULL,
    Baslik NVARCHAR(200) NOT NULL,          -- "Anlaşma özeti: Boya"
    Toplam INT NULL,                        -- anlaşılan toplam, yazılmadıysa boş
    Girdi NVARCHAR(MAX) NOT NULL,           -- anlaşma özetinin alanları (JSON), özet bundan yeniden üretilir
    EkIsler NVARCHAR(MAX) NOT NULL DEFAULT '[]', -- kabul edilip eklenen ek işler (JSON: ad, tutar, tarih)
    Teslim NVARCHAR(MAX) NULL               -- teslim kontrolünün son hali (JSON: tamam, eksik, aciklama)
);
CREATE INDEX IX_Anlasmalar_KullaniciId ON Anlasmalar (KullaniciId);
