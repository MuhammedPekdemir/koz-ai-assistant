-- Kayıtlı anlaşmalar tablosu. Mevcut Coz veritabanına eklemek için SSMS'te Coz seçiliyken bir kez çalıştırılır.
-- Yeni kurulumda veritabani.sql zaten bu tabloyu kurar. Tablo varsa bir şey yapmaz.

IF OBJECT_ID('Anlasmalar') IS NULL
BEGIN
    -- Giriş yapan kullanıcının "Anlaşmayı kaydet" ile sakladığı anlaşmalar. Ek iş kontrolü ve teslim bunlardan açılır.
    CREATE TABLE Anlasmalar (
        Id INT IDENTITY(1,1) PRIMARY KEY,
        OlusturmaZamani DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
        KullaniciId INT NOT NULL REFERENCES Kullanicilar(Id),
        IsTuru NVARCHAR(30) NOT NULL,
        Baslik NVARCHAR(200) NOT NULL,          -- "Anlaşma özeti: Boya"
        Toplam INT NULL,                        -- anlaşılan toplam, yazılmadıysa boş
        Girdi NVARCHAR(MAX) NOT NULL,           -- anlaşma özetinin alanları (JSON), özet bundan yeniden üretilir
        EkIsler NVARCHAR(MAX) NOT NULL DEFAULT '[]'  -- kabul edilip eklenen ek işler (JSON: ad, tutar, tarih)
    );
    CREATE INDEX IX_Anlasmalar_KullaniciId ON Anlasmalar (KullaniciId);
END
