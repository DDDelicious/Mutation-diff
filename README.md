# mutation-diff

Compare two PIT XML reports and see what your new tests changed.

һ���� Python ��д��С���ߣ��Ƚ����� Java PIT ������Ա��棬������ɱ�����Դ�����״̬�仯����Ϊ Markdown��

XML ������������ƥ��Ͳ�����֤�������� [ѧϰ��¼](docs/learning-notes.md)��

## �����ʲô���⣿

�� Java ��Ŀ��������Ժ󣬳��˿��ܷ֣���ϣ��֪����

- ��Щԭ��û�б�ɱ���ı����壬���ڱ���� `KILLED`��
- ��Щ���������ζ�Ϊ `SURVIVED`��
- ��Щԭ��Ϊ `KILLED`�����ڱ��������״̬��
- ��Щ������ֻ����������һ�ݱ����

## ��������

��Ҫ Python 3.10 �����ϰ汾�����谲װ������������Ҳ�����Ȱ�װ Java �� PIT��

�� Windows PowerShell �У�������Ŀ�ļ��к����У�

```powershell
py -3 mutation_diff.py examples/before.xml examples/after.xml
```

���汨�棺

```powershell
py -3 mutation_diff.py examples/before.xml examples/after.xml --output reports/comparison.md
```

macOS / Linux �� `py -3` �滻Ϊ `python3`��

ʾ��Ԥ�ڽ����

| ��Ŀ | ��� |
| --- | ---: |
| before ���������� | 3 |
| after ���������� | 3 |
| before �� KILLED ���� | 1 |
| after �� KILLED ���� | 2 |
| ��ͬ������������ KILLED | 1 |
| ���ζ�Ϊ SURVIVED | 1 |
| �� KILLED ��Ϊ����״̬ | 0 |
| ���� / ��ʧ | 0 / 0 |

`examples/` �ڵ� XML ��Ϊ��ʾ����д�Ĳ������ݣ�������ʵ��Ŀ���гɼ���ʾ����� `demo.Calculator` Ҳ�������ֿ������ Java ��Ŀ��

## ʹ���Լ��� PIT ����

����� Maven ��Ŀ�У�Ϊ���е� PIT ����������� XML �����

```xml
<outputFormats>
    <param>XML</param>
    <param>HTML</param>
</outputFormats>
```

������÷��� `pitest-maven` ����� `<configuration>` �ڣ����������� `pom.xml`���������ü� [PIT �ٷ��ĵ�](https://pitest.org/quickstart/maven/)��

������һ���������ɵ� `mutations.xml`��������Ժ������ɵڶ��ݣ��ֱ𴫸����ߣ�

```powershell
py -3 mutation_diff.py path/to/before/mutations.xml path/to/after/mutations.xml --output reports/comparison.md
```

���α���Ӧʹ��**��ͬ�ı���Դ�롢���뻷����PIT �汾������**��ֻ�ı���ԡ����й��߱�������ִ�� Java ���ԡ�

## �ȽϹ���ͷ�Χ

- ��Դ�ļ����ࡢ�����������������кš��������ӡ�ָ�������ʹ����ƥ������塣״̬��ɱ���ñ�����Ĳ������Ʋ���������ƥ�䡣
- ������ɱ����ָ���ζ��еı����壬�ӷ� `KILLED` ״̬��� `KILLED`��ֻ���±����г��ֵı����嵥����Ϊ������
- �� `status` ���࣬���� `detected="true"` ֱ����Ϊ `KILLED`��
- ״̬ͳ����仯�嵥����ͬ�� PIT �ٷ������������ǰ�����������Ҳ���жϵȼ۱��졣
- �޸ı���Դ�롢�������� PIT ���ÿ��ܸı���������ݣ���ʱ��������ʧ����Ŀ��Ҫ�˹��жϡ�
- �ظ��ı��������ݡ���Ч XML��δ֪״̬�ᱨ����󣬲���Ĭ���ԡ�
- ��ǰ�汾��С�ͱ���ΪĿ�꣬���ڴ��ж�ȡ XML����δ��֤������Ŀ���֡�

## ��Ŀ�ṹ

```text
mutation-diff/
������ mutation_diff.py             # ��ȡ��ƥ�䡢�ȽϺ����������
������ examples/
��   ������ before.xml               # �޸Ĳ���֮ǰ����ʾ����
��   ������ after.xml                # �޸Ĳ���֮�����ʾ����
��   ������ comparison.md            # ����ʾ�����ɵı���
������ tests/test_mutation_diff.py  # ��Ϊ����
������ docs/learning-notes.md       # ���������ƥ���������֤��¼
������ LICENSE                     # MIT
```

## ���в���

```powershell
py -3 -m unittest discover -s tests -v
```

## ���������ԸĽ�

- ����ʵ�� Java ʾ����Ŀ����ǰ�����ݱ��档
- �����״̬ɸѡ���档
- ������ʵ�û������Ľ���װ��������顣

## License

[MIT](LICENSE)
