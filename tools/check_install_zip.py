"""Check installation ZIP layout locally without extraction or execution."""
import sys
from zipfile import ZipFile, BadZipFile
from collections import Counter

def inspect(source):
    with ZipFile(source) as z:
        files = [i for i in z.infolist() if not i.is_dir()]
        names = [i.filename.replace(chr(92), '/').casefold() for i in files]
        if any(n.startswith('/') or ':' in n or '..' in n.split('/') for n in names):
            raise ValueError('Caminho inseguro')
        counts = Counter(names)
        if max(counts.values(), default=0)>1:
            raise ValueError('Arquivos duplicados')
        suffix = 'cuphead_data/managed/assembly-csharp.dll'
        roots = [n[:-len(suffix)] for n in names if n == suffix or n.endswith('/'+suffix)]
        if len(roots)!=1:
            raise ValueError('Esperada uma instalação com Cuphead_Data/Managed/Assembly-CSharp.dll')
        entries = dict(zip(names, files))
        for item in ['Managed/Assembly-CSharp.dll','globalgamemanagers','level0']:
            info = entries.get(roots[0]+'cuphead_data/'+item.casefold())
            if not info or not info.file_size or info.flag_bits & 1:
                raise ValueError('Ausente, vazio ou criptografado: '+item)
            with z.open(info) as f:
                if f.read(2)!=b'MZ' and item.endswith('.dll'):
                    raise ValueError('Assinatura DLL inválida')

if __name__ == '__main__':
    if len(sys.argv)!=2:
        sys.exit('Uso: python check_install_zip.py arquivo.zip')
    try:
        inspect(sys.argv[1])
    except (ValueError, OSError, BadZipFile, RuntimeError) as exc:
        sys.exit(str(exc))
    print('Estrutura mínima encontrada. Compatibilidade com o jogo ainda não testada.')
