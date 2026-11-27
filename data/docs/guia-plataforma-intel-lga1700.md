# Guia da Plataforma Intel LGA1700

Guia da loja HardwareBot sobre os processadores Intel Core de 12ª, 13ª e 14ª geração, que usam o soquete LGA1700.

## Processadores LGA1700 do catálogo

- Intel Core i5-13400F: 10 núcleos (6 de desempenho e 4 de eficiência), TDP base de 65 W. O sufixo "F" indica que o processador não tem vídeo integrado, então é obrigatório usar uma placa de vídeo dedicada.
- Intel Core i7-14700K: 20 núcleos, TDP base de 125 W. O sufixo "K" indica multiplicador desbloqueado para overclock, que só é possível em placas com chipset Z790.

## DDR4 ou DDR5: atenção na escolha da placa

Esta é a maior fonte de confusão na plataforma Intel: o soquete LGA1700 suporta tanto DDR4 quanto DDR5, mas cada placa-mãe aceita apenas um dos dois tipos.

- A ASUS Prime B760M-A D4 aceita somente DDR4. O sufixo "D4" no nome indica isso.
- A MSI PRO Z790-A WIFI aceita somente DDR5.

Antes de comprar a memória, confira sempre qual tipo a sua placa-mãe suporta. Uma memória DDR5 não encaixa em uma placa D4, e o contrário também vale.

## Chipsets B760 e Z790

- B760: não permite overclock do processador, mas suporta perfis XMP de memória. Ideal para o i5-13400F.
- Z790: permite overclock do processador e da memória e tem mais linhas PCIe e mais slots M.2. Recomendado para o i7-14700K.

## Refrigeração

O i7-14700K pode consumir bem mais que o seu TDP base sob carga intensa. Recomendamos coolers com capacidade de pelo menos 220 W, como o DeepCool AK400 ou o Noctua NH-D15. O Cooler Master Hyper 212 é adequado para o i5-13400F, mas não é recomendado para o i7-14700K.

### Kit de montagem LGA1700

Coolers mais antigos, projetados para LGA1200, não servem no LGA1700 sem um kit de adaptação, porque a furação é diferente. Todos os coolers do nosso catálogo já incluem o suporte para LGA1700 na caixa.
