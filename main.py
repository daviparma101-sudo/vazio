palavra_dict = {
            "cringe": "Algo vergonhoso ou constrangedor",
            "stalkear": "Investigar a vida de alguém online",
            "f": "Respeito por algo que acabou ou deu errado (origem nos games)",
            "glow up": "Uma grande melhoria na aparência ou na vida",
            "shippar": "Torcer pelo romance de duas pessoas",
            "based": "Alguém que mantém sua opinião contra a maioria",
            "hablou": "Falou tudo o que precisava ser dito, sem medo",
            "red flag": "Sinal de alerta sobre o comportamento de alguém",
            "divou": "Arrasou, agiu como uma diva"
            }

word = input("Digite uma palavra moderna que você não entende (escreva todo a palavra em letras minusculas): ")

if word in palavra_dict.keys():
    print(palavra_dict[word])
else:
    print("Essa palavra não está no dicionario")
    ver = input("Quer ver as palavras do dicionario?(escreva em minusculo(nao/sim))")
    if ver == "sim":
        for palavra in palavra_dict.keys():
            print(palavra)
    if ver == "nao":
        exit()
    





        
