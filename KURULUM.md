# ShiftFlow Data Studio: kurumda kurulum (Windows)

Python (PySide6) masaüstü uygulaması, PyInstaller paketi, Windows 10/11 x64; Python kurulumu gerekmez. Sunucu, veritabanı ya da internet bağlantısı gerekmez; veri kullanıcının bilgisayarında kalır.

> **Kısaca:** [Sürümler](https://github.com/ysfdurak/ShiftFlow/releases) sayfasından `ShiftFlow-windows-v<sürüm>.zip` (kurulumsuz, klasörü kopyalamak yeter) ve `.sha256` dosyası indirin,
> özetini doğrulayın, aşağıdaki sessiz kurulum komutuyla ya da Intune/SCCM ile dağıtın.

## 1. İndirip doğrulayın

```powershell
Get-FileHash .\ShiftFlow-windows-v<sürüm>.zip -Algorithm SHA256   # .sha256 dosyasıyla karşılaştırın
```

## 2. Tek bilgisayar

İndirilen dosyayı çalıştırın (ya da zip'i açıp `.exe`'yi başlatın). Kod imzası olmadığı için Windows SmartScreen
"Tanınmayan yayımcı" uyarısı verebilir: **Ek bilgi → Yine de çalıştır**. Kurumda bu uyarı yerine aşağıdaki yöntemle
özetine güvenerek izin verin.

## 3. Kurumsal dağıtım (Intune, SCCM, GPO)

```powershell
Expand-Archive ShiftFlow-windows-v<sürüm>.zip -DestinationPath "C:\Program Files\ShiftFlow"
# kısayol: "C:\Program Files\ShiftFlow\ShiftFlow.exe"
```

| Yöntem | Not |
|---|---|
| **Intune (Win32 uygulama)** | Paketi `IntuneWinAppUtil.exe -c <klasör> -s <dosya> -o <çıktı>` ile `.intunewin` yapın; yükleme komutu yukarıdaki satır, kaldırma `Remove-Item -Recurse "C:\Program Files\ShiftFlow"`. Algılama kuralı: program dosyasının varlığı. |
| **SCCM / MECM** | Aynı komutlarla "Uygulama"; algılama: dosya varlığı ve sürüm. |
| **GPO** | Başlangıç betiğiyle zip'i ağ paylaşımından kopyalayın; masaüstü kısayolunu Tercihler → Kısayollar ile verin. |
| **AppLocker / WDAC** | Kod imzası yok: kuralı **dosya özetiyle** (SHA256) yazın; her yeni sürümde güncelleyin. |

## 4. BT için: veri nerede, dışarıya ne gider?

| Soru | Cevap |
|---|---|
| Veri nerede? | `%APPDATA%\ShiftFlow` (`shiftflow.db` akış tanımları, `kurtarma\`, çalıştırma günlüğü); işlenen Excel dosyaları kullanıcının seçtiği yerde |
| Dışarıya ne gider? | Hiçbir veri. Kullanım ölçümü ya da sayaç yok. Yeni sürüm denetimi isteğe bağlıdır: kullanıcı ekrandaki soruya "Evet" demeden (ya da elle istemeden) ağ bağlantısı kurulmaz; izinle haftada bir `api.github.com`'dan yalnız son sürümün numarası **okunur** (tablo, dosya gönderilmez). Tümüyle kapatmak için `ShiftFlow.exe` yanına `guncelleme.json` → `{"kapali": true}` koyun; soru, düğme ve denetim kalkar. |
| Güncelleme? | Kendiliğinden güncellenmez. Yeni sürüm aynı yolla dağıtılır; kullanıcı verisi korunur. |
| Yönetici hakkı? | Program Files'a kopyalamak için gerekir; kullanıcı klasörüne kopyalanırsa gerekmez. |

## 5. Kullanıyorsanız haber verin (isteğe bağlı)

Kurumunuzda kullanıyorsanız [bir e-posta](mailto:iletisim@ysfdurak.com?subject=ShiftFlow%20Data%20Studio%20kurumda%20kullan%C4%B1l%C4%B1yor)
bizi sevindirir ve güvenlik güncellemelerinden haberdar olmanızı sağlar. Uygulama kendiliğinden bildirim göndermez.

## 6. Lisans

PolyForm Shield 1.0.0: kişisel, okul ve kurum içi kullanım ücretsizdir ve izin gerektirmez; satış ve rakip ürün yazılı
izne bağlıdır (`LICENSE.md`).

---

## English summary

ShiftFlow Data Studio is a Windows desktop app; no server, database or internet connection needed, data stays on the PC
(`%APPDATA%\ShiftFlow`). Download from [Releases](https://github.com/ysfdurak/ShiftFlow/releases), verify the SHA256,
then deploy with the silent command above (Intune Win32 app, SCCM or GPO). The app is not code-signed: allow it by
file hash (AppLocker/WDAC). It sends no data out (no analytics). The weekly new-version check is opt-in: without the user's
"Yes" there is no network connection; with it, only the latest version number is read from api.github.com (tables, files are never sent).
To remove it, put `guncelleme.json` with `{"kapali": true}` next to `ShiftFlow.exe`. Licence: PolyForm Shield 1.0.0 (free for
personal, school and internal use).
