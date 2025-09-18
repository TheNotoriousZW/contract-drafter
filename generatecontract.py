from langgraph.graph import StateGraph, START, END
from langgraph.types import Command, interrupt
from langchain_core.prompts import PromptTemplate
from langgraph.checkpoint.memory import InMemorySaver
from langchain_openai import ChatOpenAI
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from typing import Annotated, List
import uuid
from ContractEnums import ContractCategory, Status

load_dotenv()



class ContractState(BaseModel):
    lawyer: Annotated[str, Field(min_length=1, max_length=50, description="name of lawyer drafting contract")]
    client: Annotated[str, Field(min_length=1, max_length=50, description="name of the client for the current contract")]
    matter: Annotated[str, Field(min_length=30, description="The detail description of the clients case and need for a secure and optimal contract")]
    contract: Annotated[str, Field(min_length=100, description="generated contract")] | None = None
    category: Annotated[ContractCategory, Field(description="the category of contract we can use as a reusable template")] | None = None
    contract_type: Annotated[str, Field(description="the contract_type we can use for a reusable template")] | None = None
    revisions: Annotated[int, Field(default=0, le=3)]
    adjustments: Annotated[List[str], Field(description="a list to define the adjustments to make on a contract if revisions are needed also used to track adjustments", default=[])]
    status: Annotated[Status, Field(description="Human acceptence of the contract")]

class InputState(BaseModel):
    lawyer: Annotated[str, Field(min_length=1, max_length=50, description="name of lawyer drafting contract")]
    client: Annotated[str, Field(min_length=1, max_length=50, description="name of the client for the current contract")]
    matter: Annotated[str, Field(min_length=30, description="The detail description of the clients case and need for a secure and optimal contract")]
    revisions: Annotated[int, Field(default=0, le=3)]
    adjustments: Annotated[List[str], Field(description="a list to define the adjustments to make on a contract if revisions are needed also used to track adjustments", default=[])]
    status: Annotated[Status, Field(description="Human acceptence of the contract")]


class ContractGeneratorAgent:
    
    def __init__(self, lawyer, client, matter, llm, prompt_template, types, checkpointer):
        self.lawyer = lawyer
        self.client = client
        self.matter = matter
        self.llm = llm
        self.types = types
        self.prompt_template = prompt_template
        builder = StateGraph(state_schema=ContractState, input_schema=InputState)
        builder.add_node('categorize', self._define_contract_category)
        builder.set_entry_point('categorize')
        builder.add_node('contract_type', self._define_contract_type)
        builder.add_node('contract_writer', self._generate_contract)
        builder.add_node('contract_validator', self._validate_contract)
        self.graph = builder.compile(checkpointer=checkpointer)
   
        
    def new_config(self):
        return {"configurable": {"thread_id": str(uuid.uuid4())}}

    async def _define_contract_category(self, state):
        class OutPutSchema(BaseModel):
            category: Annotated[ContractCategory, Field(description="the single enum category")]

        prompt = """choose the category for the contract based on this client matter {matter} using one of these values 
                    [Business & Commercial, Employment & HR, Real Estate, Finance & Lending, Corporate & Governance, 
                    Intellectual Property & Technology, Healthcare & Life Sciences, Construction & Engineering, Entertainment, Media & Creative, Government & Public Sector
                    ,Dispute Resolution & Settlement, Personal & Family]"""
        
        input_prompt = self.prompt_template.from_template(prompt)
        chain = input_prompt | self.llm.with_structured_output(OutPutSchema)
        result = await chain.ainvoke({'matter': state.matter})
        
        state.category = str(result.category)
        print(state.category)
        return Command(
            goto='contract_type',
            update=state
            )
    
    async def _define_contract_type(self, state):
        class OutPutSchema(BaseModel):
            contract_type: Annotated[str, Field(description="a chosen type of contract out of the contract category")]
        prompt = """choose a type for the contract based on this client matter {matter} using one of these
                    types {types} """
        input_prompt = self.prompt_template.from_template(prompt)
        chain = input_prompt | self.llm.with_structured_output(OutPutSchema)
        state.contract_type = (await chain.ainvoke({'matter': state.matter, 'types': self.types[state.category]})).contract_type
        return Command(
            goto='contract_writer',
            update=state
        )
    
    async def _generate_contract(self, state):
        class OutPutSchema(BaseModel):
            contract: Annotated[str, Field(description="an efficient contract written for the clients case matter", min_length=100)]
        
        prompt = """ You are a expert lawyer skilled at drafting fool proof contracts for your client
                    with precision, future proofing, clarity, consistency and negotiation awareness.
                    Your job is to draft a contract for the lawyer {lawyer} and there client {client} 
                    act as the lawyer, read the client matter {matter} then write out a contract.
                    {revision}
                """ 
        input_prompt = self.prompt_template.from_template(prompt)
        chain = input_prompt | self.llm.with_structured_output(OutPutSchema)
        result = (await chain.ainvoke({'lawyer': state.lawyer, 'client': state.client, 'matter': state.matter, 'revision': state.adjustments[-1] if len(state.adjustments) > 0 else ""})).contract
        state.contract = result
        return Command(
            goto="contract_validator",
            update=state
        )

    async def _validate_contract(self, state):
        payload = {"action": "review_contract", "draft": state.contract}
        review = interrupt(payload)

        review = review
        if review['revision'] == 'no':
            return Command(goto=END, update={**state.model_dump(), 'status': Status.APPROVED})
        return Command(goto='contract_writer', update={
                **state.model_dump(),
                "status": Status.DECLINED,
                "revisions": state.revisions + 1,
                "adjustments": [*state.adjustments, str(review['revision'])]
            })
    
    def initial_state(self) -> ContractState:
        return {
            "lawyer": self.lawyer,
            "client": self.client,
            "matter": self.matter,
            "status": Status.DRAFT,
            "adjustments": [],
            "revisions": 0,
        }
  
    

    



