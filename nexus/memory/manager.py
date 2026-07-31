from nexus.memory.database import MemoryDatabase
class MemoryManager:
    def __init__(self,db:MemoryDatabase): self.db=db
    def add(self,content:str,type_:str="note",tags:list[str]|None=None,project:str|None=None)->int:
        with self.db.connect() as c:
            cur=c.execute("INSERT INTO memories(type,content,tags,project) VALUES(?,?,?,?)",(type_,content,",".join(tags or []),project)); return int(cur.lastrowid)
    def list(self,limit:int=50):
        with self.db.connect() as c: return [dict(r) for r in c.execute("SELECT * FROM memories ORDER BY id DESC LIMIT ?",(limit,))]
    def search(self,query:str,limit:int=20):
        with self.db.connect() as c: return [dict(r) for r in c.execute("SELECT m.* FROM memory_fts f JOIN memories m ON m.id=f.rowid WHERE memory_fts MATCH ? LIMIT ?",(query,limit))]
    def forget(self,id_:int)->bool:
        with self.db.connect() as c: return c.execute("DELETE FROM memories WHERE id=?",(id_,)).rowcount>0
