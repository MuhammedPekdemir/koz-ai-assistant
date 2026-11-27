-- Fiyat havuzu tablosu. Mevcut Coz veritabanına eklemek için SSMS'te Coz seçiliyken çalıştırılır.
-- Yeni kurulumda veritabani.sql zaten bu tabloyu kurar. Kaç kez çalıştırılsa da zarar vermez: tablo yoksa kurar,
-- tablo önceki sürümle kurulduysa eksik Karar sütununu ekler.

IF OBJECT_ID('Fiyatlar_Kullanici') IS NULL
BEGIN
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
END

-- Önceki sürümle kurulan tabloya Karar sütunu
IF COL_LENGTH('Fiyatlar_Kullanici', 'Karar') IS NULL
    ALTER TABLE Fiyatlar_Kullanici ADD Karar NVARCHAR(15) NULL;
