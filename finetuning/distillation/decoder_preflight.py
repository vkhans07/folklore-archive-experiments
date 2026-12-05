"""Integration check: the region decoder must accept more than twenty spans."""
import json
from lmformatenforcer import JsonSchemaParser
from protocol import span_schema,validate_spans


def main():
    prepared={'pages':[{'page_num':0,'words':[{'text':str(i),'bbox':[i*.02,.1,i*.02+.01,.2]} for i in range(30)]}]}
    value={'annotations':[{'label':'item','first_word_id':f'p0w{i}','last_word_id':f'p0w{i}'} for i in range(21)]}
    text=json.dumps(value)
    validate_spans(text,prepared,['item'])
    parser=JsonSchemaParser(span_schema(prepared,['item']))
    for c in text:
        if c not in parser.get_allowed_characters():
            raise ValueError('Decoder rejected a valid >20-region response')
        parser=parser.add_character(c)
    if not parser.can_end():raise ValueError('Decoder cannot finish')
    print('Passed: 21 source-grounded annotations accepted by the actual decoder')


if __name__=='__main__':
    main()
