-- Yeni iş kayıtları ve teslim kontrolü. Mevcut Coz veritabanına eklemek için SSMS'te Coz seçiliyken bir kez çalıştırılır.
-- Yeni kurulumda veritabani.sql bunları zaten kurar. Varsa bir şey yapmaz, mevcut kayıtlara dokunmaz.

IF OBJECT_ID('YeniIsler') IS NULL
BEGIN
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
END

IF COL_LENGTH('Anlasmalar', 'Teslim') IS NULL
    ALTER TABLE Anlasmalar ADD Teslim NVARCHAR(MAX) NULL;  -- teslim kontrolünün son hali (JSON: tamam, eksik, aciklama)
