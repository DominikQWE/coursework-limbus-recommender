# Monitoring plan

| Metric | Threshold/action | Reason |
| --- | --- | --- |
| audit issues | Якщо high_issues росте >10% за спринт — перегляд taxonomy/parser. | Контроль деградації якості тегів. |
| verified/unverified ratio | Якщо verified <2% тривалий час — план ручного ревʼю. | Надійність ключових записів. |
| duplicate id_code | Якщо >0 — блокувати merge та виправляти seed. | Порушення унікального ключа. |
| schema drift | Якщо columns != template — оновити parser або схему з changelog. | Сумісність пайплайну. |
| recommendation score drift | Якщо середній top score змінюється аномально — перевірити scoring changes/data shifts. | Стабільність рекомендацій. |
| retraining / re-ranking trigger | При накопиченні feedback labels — запуск LTR експерименту. | Перехід від baseline до навчуваного ранжування. |
