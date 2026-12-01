# Durum

Bu tablo projenin şu anki gerçek durumudur; ayrıntı `docs/` altındaki proje rehberindedir.
Her sürümde ya da doğrulamada güncellenir; `tools/durum-kontrol.mjs` CI'da tutarlılığını denetler (şablon: ysfdurak.com/sablonlar/durum).

| Alan | Değer |
|---|---|
| **Sürüm** | 3.11.2 |
| **Son doğrulama** | 2026-12-01 · GitHub proje denetim kaydı (GH-001…038) gözden geçirmesi, CI yeşil |
| **Test** | `pytest` + web derleme + Pyodide uçtan uca test + Excel yazma performans bütçesi |
| **Demo** | https://shiftflow.ysfdurak.com/ |
| **Yayın** | Tarayıcı demosu Cloudflare; Windows paketi `windows.yml` → GitHub Releases |
| **Bilinen sınır** | Windows paketi bu sürümde Windows’ta elle denenmedi. |
| **Sonraki adım** | Windows’ta son paketi kurup örnek iş akışını çalıştır (kullanıcı). |

Commit bilgisi bilerek bu tabloda yok: belge kendi commit'ini yazamaz; doğrulanan commit, CI çalıştırmasının özetinde görünür.
