# Guia da Plataforma AMD AM5

Guia da loja HardwareBot para quem vai montar um computador com processadores AMD Ryzen da série 7000, que usam o soquete AM5.

## Processadores AM5 do catálogo

O soquete AM5 é usado pelos processadores Ryzen 5 7600, Ryzen 7 7700X e Ryzen 9 7900X. O AM5 é do tipo LGA: os pinos ficam na placa-mãe, e o processador tem apenas contatos planos.

### Escolhendo o processador

- O Ryzen 5 7600 tem TDP de 65 W e é a opção de melhor custo-benefício para jogos.
- O Ryzen 7 7700X tem 8 núcleos e TDP de 105 W, equilibrado para jogos e criação de conteúdo.
- O Ryzen 9 7900X tem 12 núcleos e TDP de 170 W, indicado para edição de vídeo e renderização. Ele exige um cooler robusto.

## Placas-mãe compatíveis

As placas-mãe AM5 do catálogo usam o chipset B650: a ASUS TUF Gaming B650-PLUS e a Gigabyte B650 AORUS Elite AX. Placas com chipset B550 ou X570 são da plataforma AM4 e não aceitam processadores AM5.

### Atualização de BIOS

Placas B650 fabricadas antes do lançamento de alguns processadores podem precisar de atualização de BIOS. As duas placas do catálogo oferecem o recurso de atualização sem processador instalado (BIOS Flashback / Q-Flash Plus), feito com um pendrive formatado em FAT32.

## Memória RAM na plataforma AM5

A plataforma AM5 suporta exclusivamente memória DDR5. Memórias DDR4 não encaixam fisicamente nos slots DDR5, porque o chanfro do módulo fica em outra posição.

### Frequência e perfis EXPO

- A frequência considerada ideal para os Ryzen 7000 é DDR5 6000 MHz, como a Corsair Vengeance 32GB DDR5.
- Memórias como a Kingston Fury Beast 16GB DDR5 5600 MHz também funcionam perfeitamente, com desempenho ligeiramente menor.
- Para atingir a frequência anunciada, ative o perfil EXPO (ou XMP) na BIOS. Sem isso, a memória opera na frequência padrão JEDEC, que é mais baixa.

### Primeiro boot demorado

No primeiro boot com DDR5, a placa realiza o treinamento de memória (memory training), que pode levar de 1 a 5 minutos com a tela preta. Isso é normal: não desligue o computador nesse período.

## Refrigeração na AM5

Os coolers de soquete AM4 geralmente são compatíveis com o AM5, porque a furação é a mesma, mas é preciso confirmar com o fabricante. Para o Ryzen 9 7900X, a recomendação é um cooler com capacidade mínima de 170 W, como o DeepCool AK400 ou o Noctua NH-D15.
