from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from schemas import DraftRequest, ReviseRequest
import json
from generatecontract import ContractGeneratorAgent
from dotenv import load_dotenv
from langgraph.types import Command
from langchain_core.prompts import PromptTemplate
from langchain_openai import ChatOpenAI
from langgraph.store.memory import InMemoryStore
from contextlib import ExitStack, asynccontextmanager
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver


load_dotenv()

DSN = "postgresql://postgres:pass@localhost:5432/contractsaver"

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with AsyncPostgresSaver.from_conn_string(DSN) as cp:
        if hasattr(cp, "asetup"):
            await cp.asetup()

        app.state.checkpointer = cp
        yield
        

app = FastAPI(lifespan=lifespan)


with open(r'contract-types.json', 'r') as f:
    contract_types = json.load(f)

llm = ChatOpenAI()

def build_agent(lawyer, client, matter, checkpointer):
    return ContractGeneratorAgent(
        lawyer=lawyer,
        client=client,
        matter=matter,
        types=contract_types,
        llm=llm,
        prompt_template=PromptTemplate,
        checkpointer=checkpointer
    )


@app.post("/generate")
async def generate_contract(draft_request: DraftRequest, req: Request):
    workflow = ContractGeneratorAgent(lawyer=draft_request.lawyer, 
                                      client=draft_request.client, 
                                      matter=draft_request.matter, 
                                      types=contract_types, 
                                      llm=llm,
                                       prompt_template=PromptTemplate,
                                       checkpointer=req.app.state.checkpointer)
    if draft_request.thread_id:
        config = {"configurable": {"thread_id": draft_request.thread_id}}
    else:
        config = workflow.new_config()

    state = workflow.initial_state()
    thread_id = config['configurable']['thread_id']
    
    review_payload = None
    final_state = None

    async for event in workflow.graph.astream(state, config):
        if "__interrupt__" in event:
            
            review_payload = event['__interrupt__'][0].value
            break
        if event.get("event") == "end" and "state" in event:
            final_state = event["state"]

    if review_payload is not None:
        return JSONResponse({
            "status": "waiting_human",
            "thread_id": thread_id,
            "review": review_payload
        })

    if final_state is not None:
        return JSONResponse({"status": "completed", "thread_id": thread_id, "result": final_state})
    

@app.post("/revision")
async def revise_contract(revise_request: ReviseRequest, req: Request):

    workflow = build_agent(
        lawyer=revise_request.draft.lawyer,
        client=revise_request.draft.client,
        matter=revise_request.draft.matter,
        checkpointer=req.app.state.checkpointer
    )

    config = {"configurable": {"thread_id": revise_request.draft.thread_id}}
    
    result = await workflow.graph.ainvoke(Command(resume={'revision': revise_request.revision, 'status': revise_request.status}), config)
    return result
