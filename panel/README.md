# Uçuş Analizi

Proje klasöründeki **Ucus-Paneli.cmd** dosyasını çift tıkla. Tarayıcı otomatik açılmazsa [yerel paneli aç](http://127.0.0.1:8765/). Paneli kullanırken sunucu penceresi açık kalsın. İşin bitince çalışan testi durdurup sunucu penceresinde Ctrl+C tuşlarına basabilirsin.

## İlk inceleme

1. **DJI 0021 · Esri** kaydını seç. Sol tarafta gerçek uçuş karesini, sağda GPS kaydının çevresindeki haritayı görürsün. **Haritayı kamera yönüne çevir** seçeneği haritayı bu kesitin kayıtlı 69,2° yönüne göre döndürür ve yakınlaştırır. Bu yalnızca görsel bir yardımcıdır. Görüntülerin ölçekleri birebir aynı olmayabilir.
2. **Oynat** ile örneklenmiş karelerde gezin. 0021 kaydının yaklaşık 23 saniyelik bölümünden saniyede 5 kare alınmıştır. Oynatma hızı algoritmanın işlem hızını göstermez.
3. **Sapanca · Kıyı** ve **Otomatik · Dinamik CPU / GPU** seç. **En yüksek hata** ile 8,05 m sapmanın olduğu kareyi aç. Aynı rotadaki diğer kayıtları karşılaştırma tablosundan seçebilirsin.
4. **Yeni test** ile bir rota, yöntem ve kare sayısı seç. İlk denemede Kampüs · Google, ORB ve 3 kareyi öneririm. Ardından tam koşu için tüm kareleri seç. Aynı rota ve kare sayısıyla kıyasla. Aynı anda iki test çalıştırmak hız ölçümünü etkiler. DJI otomatik testi her karede haritayı yeniden aradığında birkaç dakika sürebilir.
5. Sonuç hazır olduğunda panel açar ve yorumlar. CSV dosyaları konum verisi içerir. Paylaşmadan önce kontrol et.

## Gerçek uçuşlar (Adım O)

- **Uçuş ve harita** listesi iki gruba ayrıldı: *Gerçek uçuş · DJI Air 3S* ve *Simülasyon*.
- **DJI 0021 · kalibre FOV 24,8°** kaydı tele kameranın ölçülen görüş açısıyla çalışır. Eski 0021 kayıtları 71,5° varsayımıyla çalışır.
- **DJI 0022 / 0018 · eğik → yer düzlemi** rotaları, eğik kameradan yer düzlemine izdüşürülmüş karelerdir. **Ham eğik kare** seçeneği açıkken soldaki görünüm videodaki kareyi gösterir. Kapalıyken izdüşümü gösterir. Kare merkezi aracın altındaki noktadır. Kamera önü gördüğü için görüntülenen alan 70–250 m ileridedir. Harita kesiti bu yüzden geniş tutulur.
- Gerçek uçuş seçiliyken **Tanı · neden konum bulunamadı?** bölümü açılır. Bu bölüm `results/step_o/tani_ozet.csv` satırlarını ve `lg_scratch/step_o/vis` görsellerini gösterir: ölçek karşılaştırması, izdüşüm üst üste görünümü, bina paralaksı ve ORB eşleşme noktaları. "tanı" satırları doğru konumu kullanır ve yalnız hata ayıklama içindir.
- Üst şeritte panelin çalıştığı Python ortamının CUDA durumu yazar. Yeni rotalar ve CUDA satırı için panel sunucusunun yeniden başlatılması gerekir: sunucu penceresinde Ctrl+C, ardından **Ucus-Paneli.cmd**.

## Sayıları nasıl okumalı?

- Mavi nokta kayıtlı referans, turuncu işaret sistemin tahmini. Mavi noktanın tek başına görünmesi konumun bulunduğunu göstermez. GPS, değerlendirme ve harita kesitini göstermek için kullanılır.
- MAP, o karede kabul edilmiş bir harita eşleşmesidir. Yanlış eşleşmeler de kabul edilebildiği için hatayı ayrıca incele.
- VO, son konumdan başlayıp kareler arası hareketi takip eder. Uzun süre harita düzeltmesi alamazsa hata birikebilir.
- LOST, konum tahmini üretilemeyen karedir. Ortalama ve en yüksek hata sadece tahmin üretilen kareleri kapsar. Çizgi işareti ölçüm olmadığını belirtir.
- FPS, hazırlık hariç ortalama işlem hızıdır. 15 FPS ortalama kare başına yaklaşık 67 ms demektir. Süre grafiği yalnızca aşama süreleri kaydedilmiş deneylerde gösterilir.
- Kampüs ve Sapanca deneylerinde kamera görüntüsü simülasyondan gelir. Gerçek uçuş başarısını ölçmek için DJI kayıtlarını ayrı değerlendir.

## Yerel dosyalar

Panel yalnızca bu bilgisayarda çalışır. Mevcut proje ortamını (.venv-lg), model ağırlıklarını ve yerel haritaları kullanır. Başka bir kurulumda proje bağımlılıklarını requirements.txt yönergelerine göre bu ortama kur. Görüntüleri ve haritaları panel/server.py içindeki ROUTES bölümünde belirtilen konumlarda hazırla.

0021 verisi bu bilgisayarda hazır. Eksikse projenin yanındaki uni-drone-analiz/datasets/real_basket_0021 klasöründen oluşturmak için proje kökünde .\.venv-lg\Scripts\python.exe panel\prepare_dji.py çalıştır. Mevcut klasörün üzerine yazılmaz. Yeni testler lg_scratch/panel_runs altında ayrı klasörlere kaydedilir. Araç hazır veri kümelerini kullanır, doğrudan yeni MP4 yüklemeyi desteklemez.
