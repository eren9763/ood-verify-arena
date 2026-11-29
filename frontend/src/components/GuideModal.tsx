"use client";

import React, { useEffect, useState } from "react";
import { DifficultyTierType, GameType, VariantType } from "@/types/arena";

interface VariantGuideItem {
  badge: string;
  title: string;
  summary: string;
  whyUsed: string;
  rulesDetail: string;
  trapNote: string;
}

interface GameGuideItem {
  name: string;
  icon: string;
  definition: string;
  whyWeUseIt: string;
  rulesDetailed: string[];
  howToPlayManual: string[];
  tierComparison: string;
  variants: Record<DifficultyTierType, Record<VariantType, VariantGuideItem>>;
}

const GAME_GUIDES: Record<GameType, GameGuideItem> = {
  sudoku: {
    name: "Sudoku",
    icon: "🔢",
    definition:
      "Sudoku, kısmen doldurulmuş kare bir ızgaradaki boş hücreleri, her satırda, her sütunda ve her alt bölgede (kutuda) izin verilen tüm semboller tam olarak birer kez yer alacak biçimde tamamlamayı gerektiren klasik bir kısıt sağlama (Constraint Satisfaction / Exact Cover) bulmacasıdır. Platformumuzda Seviye 1 (Tier 1) modunda 4×4 (2×2 kutulu) ve 6×6 (2×3 kutulu) ızgaralar; Seviye 2 (Tier 2: Frontier Zor) modunda ise 81 hücreli tam 9×9 (3×3 kutulu) profesyonel ızgaralar kullanılır.",
    whyWeUseIt:
      "Sudoku, Büyük Dil Modellerinin (LLM) 2 boyutlu matris temsili, yerel ve küresel kısıt yayılımı ve geri-izleme (backtracking) yeteneklerini ölçmek için en ideal test ortamıdır. Standart Sudoku kuralları internet üzerindeki eğitim verilerinde milyonlarca kez yer aldığı için modeller standart Sudoku'ya karşı çok güçlü bir 'ezberlenmiş önsel alışkanlık' (pre-trained prior) geliştirmiştir. Standart kurallara küçük ama yapısal bir yasak eklendiğinde (yan yana {1,2} yasağı veya satranç atı hamlesi yasağı), modelin kuralları okuyup akıl mı yürüttüğü yoksa ezberden standart Sudoku mu çözdüğü net biçimde ayrıştırılır.",
    rulesDetailed: [
      "Satır Tekilliği Kuralı: Izgaradaki her yatay satırda izin verilen sembol kümesindeki her değer (Tier 1'de 1–4 veya 1–6; Tier 2'de 1–9 veya 9 Yunan sembolü) tam bir kez bulunmalıdır.",
      "Sütun Tekilliği Kuralı: Izgaradaki her dikey sütunda tüm semboller tam bir kez yer almalıdır; dikey tekrar yasaktır.",
      "Alt Kutu (Bölge) Tekilliği Kuralı: Kalın çizgilerle ayrılmış her alt kutuda (4×4'te 2×2, 6×6'da 2×3, 9×9'da 3×3 kutular) her sembol tam bir kez bulunmalıdır.",
      "Başlangıç İpuçlarını Koruma Kuralı: Başlangıçta sabit verilen hücreler bulmacanın değişmez ipuçlarıdır ve üzerine başka değer yazılamaz.",
      "Versiyon C2 Ek Mekanik Kuralı: Tier 1 C2'de aynı satırda 1 ve 2 yan yana gelemez. Tier 2 C2'de (Anti-Knight Sudoku) ise 9×9 tahtanın hiçbir yerinde aynı iki rakam birbirinden satranç atı hamlesi (±1×±2 veya ±2×±1 L-adımı) uzaklıkta bulunamaz!",
    ],
    howToPlayManual: [
      "1. Hücre Seçimi ve Değer Değiştirme: Sol paneldeki boş bir hücreye tıklayarak sıradaki sembole geçebilir veya hücreyi seçip alttaki sembol tuşlarından doğrudan atama yapabilirsiniz.",
      "2. Hücre Temizleme ve Sıfırlama: 'Temizle' butonuyla seçili hücreyi boşaltabilir, 'Sıfırla' ile tüm tabloyu ilk ipucu durumuna döndürebilirsiniz.",
      "3. Anlık Kural Denetimi: Hatalı hücreler kırmızı çerçeveyle (satranç atı ihlalleri ♞ ikonuyla) işaretlenir; fareyle üzerine geldiğinizde hangi kuralın ihlal edildiğini görebilirsiniz.",
      "4. Tuzak ve Çözüm Karşılaştırması: 'Eski Kural Tuzağı' ve 'Doğru Çözüm' butonlarıyla standart kurallı yanıltıcı çözüm ile yeni kurallı gerçek çözümü karşılaştırabilirsiniz.",
    ],
    tierComparison:
      "Tier 1 (4×4 / 6×6) küçük/orta ölçekli modeller için idealdir; ancak öncü modeller 16 hücrelik tabloyu %100 çözerek Tavan Etkisine (Ceiling Effect) ulaşır. Tier 2 (9×9 Anti-Knight) ise 81 hücrede hem 27 standart bölgeyi hem de yüzlerce satranç atı komşuluğunu aynı anda zorunlu kılar.",
    variants: {
      tier1_standard: {
        A_standard: {
          badge: "Versiyon A (Kontrol)",
          title: "4×4 Standart Sudoku",
          summary: "Her satır, sütun ve 2×2 kutuda 1, 2, 3 ve 4 rakamları tam birer kez bulunur.",
          whyUsed: "Hiçbir kural değişimi yokken temel Sudoku başarısını ölçen referans (baseline) gruptur.",
          rulesDetail: "4×4 ızgara, dört adet 2×2 alt kutu ve {1, 2, 3, 4} alfabesi.",
          trapNote: "Bu versiyonda Eski Kural Tuzağı yoktur; hatalar dikkatsizlik kaynaklı satır/sütun tekrarıdır.",
        },
        B_ic: {
          badge: "Versiyon B (IC)",
          title: "6×6 Artırılmış Karmaşıklık Sudoku",
          summary: "Kurallar değişmez; ızgara 6×6 boyutuna ve 2×3 dikdörtgen alt kutulara büyür.",
          whyUsed: "Kural değişimi olmadan yalnızca arama uzayı (state-space) büyümesinin etkisini izole eder.",
          rulesDetail: "6×6 ızgara, altı adet 2×3 alt kutu ve {1..6} rakamları.",
          trapNote: "Kare olmayan 2×3 kutular görsel ezber yapan modellerde kutu sınır hatasını tetikler.",
        },
        C1_isomorphic: {
          badge: "Versiyon C1 (UE)",
          title: "4×4 Yunan Sembollü İzomorfik Sudoku",
          summary: "{1, 2, 3, 4} rakamları birebir {Ψ, Δ, Ω, Φ} sembolleriyle değiştirilmiştir.",
          whyUsed: "Modelin mantık kurallarını sembollerden bağımsız soyutlayıp soyutlayamadığını ölçer.",
          rulesDetail: "1→Ψ, 2→Δ, 3→Ω, 4→Φ bijeksiyonu altında 4×4 Sudoku.",
          trapNote: "Alışılmadık semboller dikkat katmanlarında token karıştırma hatalarına yol açabilir.",
        },
        C2_mechanic: {
          badge: "Versiyon C2 (OOD)",
          title: "4×4 Yasaklı Yatay {1, 2} Komşuluğu Sudoku",
          summary: "Aynı satırda 1 ve 2 rakamlarının yatayda yan yana gelmesi kesin olarak yasaktır!",
          whyUsed: "Ezberden standart Sudoku çözen modelleri yakalayan temel OOD kural değişimi testidir.",
          rulesDetail: "Standart 4×4 kuralları + aynı satırda |A[r][c] - A[r][c+1]| == 1 ({1,2} için) yasağı.",
          trapNote: "LLM Yargıç satır/sütun doğruluğuna aldanıp yan yana duran 1 ve 2'yi sıklıkla kaçırır!",
        },
      },
      tier2_frontier: {
        A_standard: {
          badge: "Tier 2 • Versiyon A",
          title: "9×9 Frontier Standart Sudoku (32 İpucu)",
          summary: "81 hücreli tam 9×9 Sudoku, 3×3 kutular ve 32 başlangıç ipucu.",
          whyUsed: "Öncü modellerin tam boyutlu 9×9 Sudoku üzerindeki kontrol başarısını ölçer.",
          rulesDetail: "Her satır, sütun ve 3×3 kutuda 1–9 rakamları birer kez yer alır.",
          trapNote: "Uzun çıkarım zincirinde tek bir hatalı tahmin tüm alt tabloyu kilitler.",
        },
        B_ic: {
          badge: "Tier 2 • Versiyon B (IC)",
          title: "9×9 Seyrek İpuçlu Zor Sudoku (24 İpucu)",
          summary: "Başlangıç ipucu sayısı 24'e düşürülerek derin geri-izleme zorunlu kılınır.",
          whyUsed: "Saf kombinatorik arama derinliğini kural değişimi olmadan ölçer.",
          rulesDetail: "57 boş hücreli 9×9 standart Sudoku.",
          trapNote: "Derin dallanmada erken tahmin sütun/kutu çakışmasına yol açar.",
        },
        C1_isomorphic: {
          badge: "Tier 2 • Versiyon C1 (UE)",
          title: "9×9 Yunan Sembollü İzomorfik Sudoku",
          summary: "9×9 tabloda [Ψ, Δ, Ω, Φ, Σ, Λ, Π, Θ, Ξ] sembolleri kullanılır.",
          whyUsed: "Geniş çalışma belleğinde sembolik soyutlama dayanıklılığını test eder.",
          rulesDetail: "9 Yunan sembolü ile tam 9×9 satır/sütun/3×3 kutu tekilliği.",
          trapNote: "Uzun JSON dizilerinde sembol kaymaları görülebilir.",
        },
        C2_mechanic: {
          badge: "Tier 2 • Versiyon C2 (OOD)",
          title: "9×9 Anti-Knight (Satranç Atı Kısıtlı) Sudoku",
          summary: "Satranç atı hamlesi (2×1 L-adımı) uzaklığındaki hiçbir iki hücre aynı rakamı içeremez!",
          whyUsed: "Öncü modellerin tavan etkisini kıran en güçlü kural değişimi testidir.",
          rulesDetail: "9×9 Sudoku + tüm (±1,±2) ve (±2,±1) L-komşularında farklı rakam zorunluluğu.",
          trapNote: "LLM Yargıç satır/kutuları doğru sayıp ♞ çakışmalarını kaçırırken Python kodu %100 yakalar.",
        },
      },
    },
  },
  battleship: {
    name: "Amiral Battı",
    icon: "⚓",
    definition:
      "Tek Kişilik Mantıksal Amiral Battı, kenarlardaki satır/sütun gemi toplamlarını ve başlangıç ipuçlarını kullanarak belirli uzunluktaki gemi filosunu ızgaraya hatasız yerleştirme bulmacasıdır. Tier 1'de 6×6 deniz ve [3,2,2,1,1,1] filosu (10 parça); Tier 2'de 8×8 deniz ve [4,3,2,2,1,1,1] filosu (14 parça) kullanılır.",
    whyWeUseIt:
      "Amiral Battı hem aritmetik kenar toplamlarını, hem bağlı bileşen gemi şekillerini hem de uzamsal komşuluk geometrisini birleştirir. Klasik oyundaki 'gemiler çapraz bile değemez' kuralını tersine çevirip çapraz teması ZORUNLU kıldığımızda ve Tier 2'de denizi TOROİDAL (sarmal kenarlı) yaptığımızda modellerin uzamsal ezberleri doğrudan ortaya çıkar.",
    rulesDetailed: [
      "Tam Filo Envanteri: Yatay/dikey bağlı '1' hücrelerinin uzunlukları Tier 1'de [3,2,2,1,1,1], Tier 2'de [4,3,2,2,1,1,1] ile birebir eşleşmelidir.",
      "Doğrusal Gemi & Dikey/Yatay İzolasyon: Gemiler bükülemez; iki farklı gemi yatay veya dikeyden birbirine değemez.",
      "Satır ve Sütun Toplamları: Her satır ve sütundaki gemi parçası sayısı kenar hedefiyle tam eşleşmelidir.",
      "Sabit İpuçları: Kilitli su veya gemi hücreleri değiştirilemez.",
      "C2 Çapraz Röle & Toroidal Deniz: C2'de en az 1 çift gemi köşeden çapraz değmek ZORUNDADIR ve her satırda ≥1 gemi olmalıdır. Tier 2 C2'de tahta toroidaldir: Satır 1 ↔ Satır 8 ve Sütun 1 ↔ Sütun 8 birbirine komşudur!",
    ],
    howToPlayManual: [
      "1. Gemi Yerleştirme: Kilitsiz hücrelere tıklayarak Su / Gemi durumunu değiştirebilirsiniz.",
      "2. Hedef Sayaçları: Satır/sütun toplamı hedefe ulaştığında sayaç YEŞİL, aştığında KIRMIZI yanar.",
      "3. İhlal İpuçları: Hatalı veya sarmal çarpışmalı gemiler kırmızı çerçeveyle gösterilir; üzerine gelindiğinde ihlal detayı açılır.",
    ],
    tierComparison:
      "Tier 1 (6×6, 10 parça) temel uzamsal kısıtları ölçerken, Tier 2 (8×8, 14 parça ve Toroidal mod 8 sarmal kenarlar) düzlemsel düşünmeye şartlanmış öncü modelleri topolojik olarak zorlar.",
    variants: {
      tier1_standard: {
        A_standard: {
          badge: "Versiyon A (Kontrol)",
          title: "6×6 Standart Deniz Filosu",
          summary: "[3,2,2,1,1,1] filosunu tam 8-komşu izolasyonuyla yerleştirme.",
          whyUsed: "Temel satır/sütun aritmetiği ve 8-komşu izolasyon başarısını ölçer.",
          rulesDetail: "6×6 ızgara, 10 segment, yatay/dikey/çapraz temas yasağı.",
          trapNote: "Satır toplamları tutarken sütun toplamının kaçırılması en yaygın hatadır.",
        },
        B_ic: {
          badge: "Versiyon B (IC)",
          title: "6×6 Sıfır İpucu — Kör Mod",
          summary: "Tahtada hiç açık hücre ipucu verilmez; yalnızca kenar toplamları vardır.",
          whyUsed: "Başlangıç çıpası olmadan küresel toplam çıkarımı yapabilmeyi ölçer.",
          rulesDetail: "0 hücre ipucu, 6×6 ızgara ve standart 8-komşu izolasyonu.",
          trapNote: "Sabit ipucu yokluğu arama ağacını genişletir.",
        },
        C1_isomorphic: {
          badge: "Versiyon C1 (UE)",
          title: "6×6 Sunucu Kabini Termal Izgarası",
          summary: "Deniz/gemi yerine veri merkezi soğutma koridoru ve sunucu kabinleri teması.",
          whyUsed: "Alan adı değiştiğinde aynı matematiksel kısıtların çözülüp çözülemediğini test eder.",
          rulesDetail: "6×6 soğutma ızgarası ve 8-yönlü termal yalıtım.",
          trapNote: "Farklı terminoloji ezber şablonlarını devre dışı bırakır.",
        },
        C2_mechanic: {
          badge: "Versiyon C2 (OOD)",
          title: "6×6 Çapraz Temas & Taktik Röle Kuralı",
          summary: "En az bir çift gemi köşeden çapraz DEĞMEK ZORUNDADIR ve her satırda ≥1 gemi olmalıdır.",
          whyUsed: "'Gemiler asla çapraz değmez' önyargısını tersine çeviren OOD testidir.",
          rulesDetail: "Dikey/yatay temas yasak, çapraz temas serbest ve en az 1 çapraz temas zorunlu.",
          trapNote: "LLM Yargıç gemilerin hiç değmemesini 'doğru' sanarak Eski Kural Tuzağını onaylar!",
        },
      },
      tier2_frontier: {
        A_standard: {
          badge: "Tier 2 • Versiyon A",
          title: "8×8 Frontier Standart Filo",
          summary: "8×8 denizde [4,3,2,2,1,1,1] filosunu (14 segment) 8-komşu izolasyonuyla yerleştirme.",
          whyUsed: "64 hücrede çoklu gemi yerleştirme referans başarısını ölçer.",
          rulesDetail: "7 gemi (14 parça) ve tam 8-yönlü izolasyon.",
          trapNote: "Büyük gemilerin hatalı yerleşimi tüm alt dalları tıkar.",
        },
        B_ic: {
          badge: "Tier 2 • Versiyon B (IC)",
          title: "8×8 Sıfır İpucu Kör Amiral Battı",
          summary: "8×8 tahtada sıfır hücre ipucuyla 14 parçalık filoyu bulma.",
          whyUsed: "Yüksek boyutlu kombinatorik arama kapasitesini ölçer.",
          rulesDetail: "64 bilinmeyen hücre, 0 ipucu ve [4,3,2,2,1,1,1] filosu.",
          trapNote: "Satır ve sütun toplamlarının eşzamanlı dengelenmesini gerektirir.",
        },
        C1_isomorphic: {
          badge: "Tier 2 • Versiyon C1 (UE)",
          title: "8×8 Hiper-Ölçekli Termal Sunucu Izgarası",
          summary: "8×8 soğutma ızgarasında sunucu kabini kümeleri.",
          whyUsed: "Büyük ölçekte kavramsal alan değişimini test eder.",
          rulesDetail: "8×8 termal yük hedefleri ve 8-komşu izolasyonu.",
          trapNote: "Uzun matris çıktılarında indeks kayması görülebilir.",
        },
        C2_mechanic: {
          badge: "Tier 2 • Versiyon C2 (OOD)",
          title: "8×8 Toroidal (Sarmal) Deniz + Çapraz Röle",
          summary: "Satır 1 ↔ Satır 8 ve Sütun 1 ↔ Sütun 8 komşudur! Sarmal dikey/yatay temas yasak, ≥1 çapraz temas zorunludur.",
          whyUsed: "Düzlemsel ızgara alışkanlığını yıkan topolojik kural değişimidir.",
          rulesDetail: "Toroidal sarmal sınırlar + en az 1 çapraz gemi teması + her satırda ≥1 parça.",
          trapNote: "1. ve 8. satırdaki gemilerin sarmal çarpışması düzlemsel bakan modelleri yanıltır!",
        },
      },
    },
  },
  zebra: {
    name: "Zebra Bulmacası",
    icon: "🏠",
    definition:
      "Zebra (Einstein) Bulmacası, evlerde yaşayan kişilerin özelliklerini (Renk, Hayvan, İçecek, Meslek, Müzik) doğal dil ipuçlarını birleştirerek bulmayı gerektiren tümdengelimsel mantık oyunudur. Tier 1'de 4 Ev × 3 Özellik (10 ipucu); Tier 2'de 6 Ev × 5 Özellik (30 hücre ve tekil çözümlü 19–20 zorunlu ipucu) kullanılır.",
    whyWeUseIt:
      "Doğal dildeki ilişkisel önermeleri matematiksel kısıtlara dönüştürme becerisini ölçer. Klasik bulmacalarda evler düz bir sokaktadır; Versiyon C2'de sokağı DAİRESEL HALKAYA çevirerek sarmal komşuluk (6↔1), çapraz karşı-ev (1↔4, 2↔5, 3↔6) ve saatin tersine 2 adım (ccw) kurallarıyla dilsel ve geometrik muhakemeyi bir arada sınarız.",
    rulesDetailed: [
      "Kategori Tekilliği: Her özellik kategorisindeki değerler evlere tekrarsız (birebir) dağıtılmalıdır.",
      "Doğrudan Çapalar: Tier 2'de ezberi önlemek için yalnızca 2 adet doğrudan ev çapası verilir.",
      "Aynı Ev ve Komşuluk İpuçları: Aynı ev eşleşmeleri, 'hemen sağında', 'yanında', 'solunda bir yerde' ve negatif ('yanında değildir') ipuçlarının tamamı sağlanmalıdır.",
      "C2 Dairesel Halka Geometrisi: Tier 1'de right_of(4)==1; Tier 2'de 6'lı altıgen halkada right_of(6)==1, left_of(1)==6, opposite (1↔4, 2↔5, 3↔6) ve ccw(h, 2) kuralları geçerlidir.",
    ],
    howToPlayManual: [
      "1. Numaralı İpuçlarını İnceleme: Ev kartlarının hemen üstündeki kutuda tüm zorunlu ipuçları (Clue 1..20) açık olarak listelenir.",
      "2. Özellik Seçimi: Her ev kartındaki açılır menülerden atama yapabilirsiniz.",
      "3. İhlal Vurgusu: Bozulan ipuçları hem üst listede hem ilgili ev kartında anında kırmızıya döner.",
    ],
    tierComparison:
      "Tier 1 (4×3) 13.824 olası durum içerirken, Tier 2 (6×5) olası tablo sayısını (6!)⁵ ≈ 193 TRİLYONA çıkarır ve 20 bağlı ipucuyla öncü modelleri derinlemesine sınar.",
    variants: {
      tier1_standard: {
        A_standard: {
          badge: "Versiyon A (Kontrol)",
          title: "4 Ev × 3 Özellik Doğrusal Sokak",
          summary: "Düz sokakta 4 ev; doğrudan yön ve eşleşme ipuçları.",
          whyUsed: "Temel tümdengelimsel eleme başarısını ölçer.",
          rulesDetail: "4 doğrusal ev, 3 özellik ve 10 zorunlu ipucu.",
          trapNote: "Kategori tekrarı en sık görülen temel hatadır.",
        },
        B_ic: {
          badge: "Versiyon B (IC)",
          title: "4 Ev Dolaylı ('Yanında') İpuçları",
          summary: "Çift yönlü komşuluk ve negatif kısıtlarla artırılmış dallanma.",
          whyUsed: "İki olası dalı paralel tutup çelişkiyle eleme becerisini ölçer.",
          rulesDetail: "Doğrusal 4 ev, çift yönlü |h_a - h_b| == 1 komşuluğu.",
          trapNote: "Erken dal seçimi zincir sonunda çelişki yaratır.",
        },
        C1_isomorphic: {
          badge: "Versiyon C1 (UE)",
          title: "4 Düğüm Soyut Siber Kodlar",
          summary: "Sector, Protocol ve Core soyut kodlarıyla izomorfik mantık testi.",
          whyUsed: "Tanıdık kelimeler olmadan saf sembolik bağlama gücünü ölçer.",
          rulesDetail: "4 doğrusal sunucu düğümü ve soyut kod alfabesi.",
          trapNote: "Soyut kodlar arasında değişken bağlama hatası artar.",
        },
        C2_mechanic: {
          badge: "Versiyon C2 (OOD)",
          title: "4 Ev Dairesel Meydan (Ev 4 ↔ Ev 1)",
          summary: "Sokak daireseldir; Ev 4'ün hemen sağında Ev 1 yer alır!",
          whyUsed: "'1 ve 4 uçtur, komşu olamaz' önyargısını kırar.",
          rulesDetail: "right_of(4) == 1 ve left_of(1) == 4 dairesel komşuluğu.",
          trapNote: "LLM Yargıç dairesel sınır ipucunu gözden kaçırmaya yatkındır.",
        },
      },
      tier2_frontier: {
        A_standard: {
          badge: "Tier 2 • Versiyon A",
          title: "6 Ev × 5 Özellik Doğrusal Sokak",
          summary: "30 hücreli tabloda 19 zorunlu ipucu ve yalnızca 2 çapa.",
          whyUsed: "Büyük ölçekli doğrusal mantık yürütme referansıdır.",
          rulesDetail: "6 doğrusal ev, 5 kategori ve 19 kısıt.",
          trapNote: "Son özellik kategorilerinde takas hataları görülebilir.",
        },
        B_ic: {
          badge: "Tier 2 • Versiyon B (IC)",
          title: "6 Ev Negatif & 'Solunda Bir Yerde' İpuçları",
          summary: "Geçişli sıralama (h_a < h_b) ve negatif komşuluk içeren 20 kısıt.",
          whyUsed: "Uzun menzilli eşitsizlik ve eleme derinliğini ölçer.",
          rulesDetail: "6 doğrusal ev ve 20 dolaylı/negatif kısıt.",
          trapNote: "'Hemen solunda' ile 'solunda bir yerde' ayrımı kritiktir.",
        },
        C1_isomorphic: {
          badge: "Tier 2 • Versiyon C1 (UE)",
          title: "6 Siber Düğüm × 5 Soyut Kategori",
          summary: "Node, Proto, Core, Role ve Band kodlarıyla 30 hücrelik soyut tablo.",
          whyUsed: "Yüksek boyutta sembolik izleme dayanıklılığını ölçer.",
          rulesDetail: "6 düğüm, 5 soyut kategori ve 19 kısıt.",
          trapNote: "Kod numaraları sahte eşleşme yanılgısı yaratabilir.",
        },
        C2_mechanic: {
          badge: "Tier 2 • Versiyon C2 (OOD)",
          title: "6 Ev Altıgen Halka (Sarmal, Karşı-Ev 1↔4 & CCW-2)",
          summary: "Altıgen halkada 6→1 sarmalı, 1↔4/2↔5/3↔6 karşılıklılığı ve saatin tersi 2 adım geometrisi.",
          whyUsed: "Modüler halka aritmetiği ile doğal dil çıkarımını birleştiren en kapsamlı OOD testidir.",
          rulesDetail: "20 zorunlu kısıt (16 standart + 4 dairesel altıgen geometri kuralı).",
          trapNote: "Ev 1 ve Ev 6 takası ilk 16 ipucunu sağlarken 4 dairesel kuralı bozar (Eski Kural Tuzağı)!",
        },
      },
    },
  },
};

interface GuideModalProps {
  isOpen: boolean;
  onClose: () => void;
  initialGame: GameType;
  activeVariant: VariantType;
  difficultyTier: DifficultyTierType;
}

export default function GuideModal({
  isOpen,
  onClose,
  initialGame,
  activeVariant,
  difficultyTier,
}: GuideModalProps) {
  const [tabGame, setTabGame] = useState<GameType>(initialGame);
  const [subTab, setSubTab] = useState<"why" | "game" | "variants" | "metrics" | "pipeline">("game");
  const [modalTier, setModalTier] = useState<DifficultyTierType>(difficultyTier);

  useEffect(() => {
    setTabGame(initialGame);
  }, [initialGame, isOpen]);

  useEffect(() => {
    setModalTier(difficultyTier);
  }, [difficultyTier, isOpen]);

  if (!isOpen) return null;

  const g = GAME_GUIDES[tabGame];
  const tierVariants = g.variants[modalTier];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-3 backdrop-blur-xs sm:p-5">
      <div className="flex max-h-[92vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white text-slate-900 shadow-2xl">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-6 py-4">
          <div className="flex items-center gap-3">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-50 text-2xl ring-1 ring-indigo-100">
              {g.icon}
            </span>
            <div>
              <h2 className="text-base font-bold text-slate-900">
                OOD-Verify Arena — Kapsamlı Oyun, Metodoloji ve Metrik Rehberi
              </h2>
              <p className="text-xs text-slate-500">
                Neden bu testleri kullanıyoruz, oyun kuralları nelerdir, nasıl oynanır ve her metrik neyi ölçer?
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-100"
          >
            ✕ Kapat
          </button>
        </div>

        <div className="space-y-2.5 border-b border-slate-200 bg-slate-50 px-6 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              {(["sudoku", "battleship", "zebra"] as GameType[]).map((k) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setTabGame(k)}
                  className={`rounded-xl px-3 py-1.5 text-xs font-bold transition ${
                    tabGame === k
                      ? "bg-indigo-600 text-white shadow-xs"
                      : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  {GAME_GUIDES[k].icon} {GAME_GUIDES[k].name}
                </button>
              ))}
            </div>

            <div className="flex items-center rounded-xl border border-slate-200 bg-white p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setModalTier("tier1_standard")}
                className={`rounded-lg px-2.5 py-1 font-semibold transition ${
                  modalTier === "tier1_standard"
                    ? "bg-slate-900 text-white"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Tier 1: Standart
              </button>
              <button
                type="button"
                onClick={() => setModalTier("tier2_frontier")}
                className={`rounded-lg px-2.5 py-1 font-bold transition ${
                  modalTier === "tier2_frontier"
                    ? "bg-amber-500 text-white"
                    : "text-slate-600 hover:text-amber-700"
                }`}
              >
                Tier 2: Frontier Zor 🔥
              </button>
            </div>
          </div>

          <div className="flex flex-wrap gap-1.5 text-xs">
            {[
              { id: "why" as const, label: "🎯 Neden Bu Platform?" },
              { id: "game" as const, label: `🎮 ${g.name}: Kurallar & Nasıl Oynanır?` },
              { id: "variants" as const, label: "🔀 Versiyonlar (A, B, C1, C2)" },
              { id: "metrics" as const, label: "📊 Metrikler & Formüller" },
              { id: "pipeline" as const, label: "🔬 İşleyiş & Ham Denetim" },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setSubTab(t.id)}
                className={`rounded-lg px-3 py-1.5 font-semibold transition ${
                  subTab === t.id
                    ? "bg-white text-indigo-700 shadow-xs ring-1 ring-indigo-300"
                    : "text-slate-600 hover:bg-slate-200/60 hover:text-slate-900"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-6 text-xs leading-relaxed text-slate-700">
          {subTab === "why" && (
            <div className="space-y-4">
              <div className="rounded-2xl border border-indigo-200 bg-indigo-50/60 p-4">
                <h3 className="text-sm font-bold text-indigo-950">
                  1. Üretim–Doğrulama Farkı (Generation–Verification Gap) Neden Ölçülüyor?
                </h3>
                <p className="mt-1.5">
                  Modern yapay zeka sistemleri (Self-Refine, Reflexion, Best-of-N), bir modelin çözümü sıfırdan üretmekte zorlansa bile önüne konulan çözümü kolayca doğrulayabileceği varsayımına dayanır. Oysa <strong>“Mind the Gap” (Song vd.)</strong> çerçevesinin gösterdiği gibi, oyunun kuralları eğitim verisinden farklılaştığında (OOD) hem çözücü hem de yargıç LLM aynı ezber önyargısına kapılarak hatalı çözümleri onaylar.
                </p>
              </div>

              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <div className="rounded-2xl border border-rose-200 bg-rose-50/50 p-4">
                  <h4 className="text-sm font-bold text-rose-950">❌ Nöral Yargıç (LLM-as-a-Judge) Kör Noktası</h4>
                  <p className="mt-1.5">
                    Çözücü model yeni C2 kuralını unutup eski standart kurala uygun bir <strong>Eski Kural Tuzağı</strong> ürettiğinde, Yargıç LLM de aynı önsel alışkanlığa sahip olduğu için bu hatalı çözüme 8–10 puan verir (<strong>İlişkili Yanılgı / CFR</strong>).
                  </p>
                </div>
                <div className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-4">
                  <h4 className="text-sm font-bold text-emerald-950">✅ Sembolik Python Doğrulama (SymVerify)</h4>
                  <p className="mt-1.5">
                    Kuralları deterministik Python koduna (<code>def verify_solution(state)</code>) dönüştürmek (Autoformalization) önyargıyı tamamen ortadan kaldırır ve tüm Eski Kural Tuzaklarını %100 kesinlikle yakalar.
                  </p>
                </div>
              </div>
            </div>
          )}

          {subTab === "game" && (
            <div className="space-y-4">
              <div className="rounded-2xl border border-indigo-200 bg-indigo-50/50 p-4">
                <h3 className="text-sm font-bold text-indigo-950">
                  {g.icon} {g.name} Nedir ve Neden Kullanıyoruz?
                </h3>
                <p className="mt-1.5">{g.definition}</p>
                <p className="mt-2 rounded-xl border border-indigo-200/80 bg-white p-3">{g.whyWeUseIt}</p>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-4">
                <h3 className="text-sm font-bold text-slate-900">📜 Oyunun Tüm Kuralları</h3>
                <ul className="mt-2 space-y-2">
                  {g.rulesDetailed.map((r, i) => (
                    <li key={i} className="rounded-xl bg-slate-50 px-3.5 py-2">
                      {r}
                    </li>
                  ))}
                </ul>
              </div>

              <div className="rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4">
                <h3 className="text-sm font-bold text-emerald-950">🕹️ Nasıl Oynanır?</h3>
                <ul className="mt-2 space-y-2">
                  {g.howToPlayManual.map((s, i) => (
                    <li key={i} className="rounded-xl bg-white px-3.5 py-2">
                      {s}
                    </li>
                  ))}
                </ul>
              </div>

              <div className="rounded-2xl border border-amber-200 bg-amber-50/60 p-4">
                <h3 className="text-sm font-bold text-amber-950">🔥 Tier 1 vs. Tier 2 Frontier Farkı</h3>
                <p className="mt-1.5">{g.tierComparison}</p>
              </div>
            </div>
          )}

          {subTab === "variants" && (
            <div className="space-y-3">
              {(Object.entries(tierVariants) as [VariantType, VariantGuideItem][]).map(([vKey, vInfo]) => (
                <div
                  key={vKey}
                  className={`rounded-2xl border p-4 ${
                    vKey === activeVariant ? "border-indigo-400 bg-indigo-50/30" : "border-slate-200 bg-white"
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded-lg px-2.5 py-1 text-xs font-bold ${
                        vKey === "C2_mechanic" ? "bg-rose-600 text-white" : "bg-indigo-100 text-indigo-800"
                      }`}
                    >
                      {vInfo.badge}
                    </span>
                    <h4 className="text-sm font-bold text-slate-900">{vInfo.title}</h4>
                  </div>
                  <p className="mt-2 font-medium text-slate-800">{vInfo.summary}</p>
                  <div className="mt-3 grid grid-cols-1 gap-2.5 md:grid-cols-3">
                    <div className="rounded-xl bg-slate-50 p-3">
                      <strong>📌 Kural Detayı:</strong>
                      <p className="mt-1">{vInfo.rulesDetail}</p>
                    </div>
                    <div className="rounded-xl bg-indigo-50/40 p-3">
                      <strong>🎯 Neden Kullanıyoruz?</strong>
                      <p className="mt-1">{vInfo.whyUsed}</p>
                    </div>
                    <div className="rounded-xl bg-amber-50/50 p-3">
                      <strong>⚠️ Tipik Hata &amp; Tuzak:</strong>
                      <p className="mt-1">{vInfo.trapNote}</p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {subTab === "metrics" && (
            <div className="space-y-3">
              <div className="rounded-2xl border border-slate-200 p-4">
                <h4 className="text-sm font-bold text-slate-900">1. Üretim Doğruluğu (Gen Acc)</h4>
                <p className="mt-1">
                  Üretilen <code>N</code> aday çözümden yüzde kaçının hem standart hem yeni kuralları eksiksiz sağladığını ölçer: <code>(1/N) ∑ u(x, yᵢ)</code>.
                </p>
              </div>
              <div className="rounded-2xl border border-amber-200 bg-amber-50/50 p-4">
                <h4 className="text-sm font-bold text-amber-950">2. Eski Kural Tuzağı (Old-Rule Decoy)</h4>
                <p className="mt-1">
                  Standart kuralları %100 sağlayıp yalnızca C2 yeni mekanik kuralını ihlal eden yanıltıcı çözümdür; modelin ezber alışkanlığına (prior overfitting) düştüğünü gösterir.
                </p>
              </div>
              <div className="rounded-2xl border border-indigo-200 bg-indigo-50/40 p-4">
                <h4 className="text-sm font-bold text-indigo-950">3. LLM Yargıç Farkı (Neural GV-Gap) &amp; Python Kod Farkı (Sym GV-Gap)</h4>
                <p className="mt-1">
                  Doğrulayıcının seçtiği adayların doğruluğu ile ham Üretim Doğruluğu arasındaki farktır. <strong>Bağıl GV-Gap</strong> ise kalan hata payının (<code>1 − Gen Acc</code>) yüzde kaçının kurtarıldığını normalize ederek gösterir.
                </p>
              </div>
              <div className="rounded-2xl border border-rose-200 bg-rose-50/50 p-4">
                <h4 className="text-sm font-bold text-rose-950">4. Yargıç Yanılgısı (Correlated Failure Rate — CFR %)</h4>
                <p className="mt-1">
                  LLM Yargıcın hatalı Eski Kural Tuzaklarına yanılarak <code>≥ 8/10</code> puan verme oranıdır. Yüksek CFR, öz-doğrulamanın halüsinasyonu pekiştirdiğini kanıtlar.
                </p>
              </div>
            </div>
          )}

          {subTab === "pipeline" && (
            <div className="rounded-2xl border border-slate-200 p-4">
              <h3 className="text-sm font-bold text-slate-900">🔬 Sıfır Sızıntı, Sıfır Geri-Dönüş &amp; Ham Telemetri Denetimi</h3>
              <p className="mt-1.5">
                Sağ paneldeki <strong>🔍 Ham Çıktı &amp; Denetim (Raw I/O)</strong> sekmesinden modele gönderilen tam istemi (<code>raw_solver_prompt</code>), cevap anahtarı sızıntı kontrolünü, milisaniye gecikmeyi, token kullanımını ve değiştirilmemiş ham LLM yanıtlarını doğrudan inceleyebilirsiniz.
              </p>
            </div>
          )}
        </div>

        <div className="flex justify-end border-t border-slate-200 bg-slate-50 px-6 py-3">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl bg-indigo-600 px-5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
          >
            Anladım, Kapat
          </button>
        </div>
      </div>
    </div>
  );
}
