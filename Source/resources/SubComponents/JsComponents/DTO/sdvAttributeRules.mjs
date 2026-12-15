export default class sdvAttributeRules{
    constructor(aggregationRuleResponse){
        this.attributetablename = aggregationRuleResponse["attributetablename"]
        this.attributecolumnname = aggregationRuleResponse["attributecolumnname"]
        this.attributetype = aggregationRuleResponse["attributetype"]
        this.attributeprecision = aggregationRuleResponse['attributeprecision']
        this.ruledesign = aggregationRuleResponse["ruledesign(2)"]
        this.tiebreakdomainname = aggregationRuleResponse["tiebreakdomainname"]
        this.complevelattribflag = aggregationRuleResponse["complevelattribflag"]
        this.attributelogicaldatatype = aggregationRuleResponse["attributelogicaldatatype"]
        this.sqlwhereclause = aggregationRuleResponse["sqlwhereclause"]
        this.primaryconcolname = aggregationRuleResponse["primaryconcolname"]
        this.pcclogicaldatatype = aggregationRuleResponse["pcclogicaldatatype"]
        this.secondaryconcolname = aggregationRuleResponse["secondaryconcolname"]
        this.scclogicaldatatype = aggregationRuleResponse["scclogicaldatatype"]
        this.nasisrulename = aggregationRuleResponse["nasisrulename"]
        this.cmonthlevelattribflag = aggregationRuleResponse["cmonthlevelattribflag"]
        this.horzlevelattribflag = aggregationRuleResponse["horzlevelattribflag"]
        this.horzaggmeth = aggregationRuleResponse["horzaggmeth"]
        this.effectivelogicaldatatype = aggregationRuleResponse["effectivelogicaldatatype"]
    }
}