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
| Dışarıya ne gider? | Hiçbir şey. Uygulama kullanım ölçümü, sayaç ya da güncelleme denetimi göndermez. |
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
file hash (AppLocker/WDAC). It sends nothing out (no analytics, no update check). Licence: PolyForm Shield 1.0.0 (free for
personal, school and internal use).
